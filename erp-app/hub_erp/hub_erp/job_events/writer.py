# License: MIT
"""Writes finished spans to a local file as OTLP JSON lines: one `ExportTraceServiceRequest` per line.

The ready-made OpenTelemetry file exporters are not stable, so this is a small exporter of our own on the SDK's
stable `SpanExporter` interface. The encoding uses only stable, public pieces:

- `encode_spans` of `opentelemetry-exporter-otlp-proto-common` (Stable) turns the spans into the OTLP protobuf
  message, grouped by resource and scope.
- protobuf's `MessageToDict` turns that message into the proto3 JSON form: lowerCamelCase keys, enums as integers,
  64-bit integers as strings.
- The OTLP JSON encoding differs from proto3 JSON in one place: trace and span ids are hex, not base64. `_hex_ids`
  makes that change.

One file per process per day, `<folder>/<YYYY-MM-DD>/<host>-<pid>.otlp.jsonl` (UTC day). A worker that forks a
process per job makes one file per job run. Each export opens the file, appends one line and closes it, so a forked
process never writes through its parent's file. A file that has reached the size cap takes no more lines: the spans
are dropped, and the first drop of each file is logged once. An export never raises.
"""

import base64
import json
import logging
import os
import socket
import threading
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from google.protobuf.json_format import MessageToDict
from opentelemetry.exporter.otlp.proto.common.trace_encoder import encode_spans
from opentelemetry.sdk.trace import ReadableSpan
from opentelemetry.sdk.trace.export import SpanExporter, SpanExportResult

# The size a file may reach in a day, per process. A line that would pass it is dropped.
MAX_FILE_BYTES = 50 * 1024 * 1024
SUFFIX = ".otlp.jsonl"
# The OTLP JSON keys whose values are ids, written in hex.
ID_KEYS = ("traceId", "spanId", "parentSpanId")

logger = logging.getLogger(__name__)


class OtlpJsonFileExporter(SpanExporter):
	"""Appends each export as one OTLP JSON line to this process's file of the day under `folder`."""

	def __init__(
		self,
		folder: Path,
		max_file_bytes: int = MAX_FILE_BYTES,
		now: Callable[[], datetime] = lambda: datetime.now(UTC),
	):
		self.folder = Path(folder)
		self.max_file_bytes = max_file_bytes
		self.now = now
		# The files that are full, so that the first drop of each is logged once.
		self._full: set[Path] = set()
		self._lock = threading.Lock()

	def path(self) -> Path:
		"""This process's file of the day."""
		day = self.now().strftime("%Y-%m-%d")
		return self.folder / day / f"{socket.gethostname()}-{os.getpid()}{SUFFIX}"

	def export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
		try:
			return self._export(spans)
		except Exception:
			logger.exception("Job spans could not be written")
			return SpanExportResult.FAILURE

	def _export(self, spans: Sequence[ReadableSpan]) -> SpanExportResult:
		if not spans:
			return SpanExportResult.SUCCESS

		line = (json.dumps(otlp_json(spans), separators=(",", ":")) + "\n").encode()
		path = self.path()

		with self._lock:
			path.parent.mkdir(parents=True, exist_ok=True)
			size = path.stat().st_size if path.exists() else 0
			if size + len(line) > self.max_file_bytes:
				return self._drop(path)

			with path.open("ab") as file:
				file.write(line)

		return SpanExportResult.SUCCESS

	def _drop(self, path: Path) -> SpanExportResult:
		if path not in self._full:
			self._full.add(path)
			logger.warning("Job spans file %s is full; spans are dropped until the next day", path)

		return SpanExportResult.FAILURE

	def shutdown(self) -> None:
		# Nothing to close: each export opens and closes the file itself.
		pass

	def force_flush(self, timeout_millis: int = 30000) -> bool:
		return True


def otlp_json(spans: Sequence[ReadableSpan]) -> dict:
	"""The spans as one OTLP JSON `ExportTraceServiceRequest`."""
	message = MessageToDict(encode_spans(spans), use_integers_for_enums=True)

	for resource_spans in message.get("resourceSpans", []):
		for scope_spans in resource_spans.get("scopeSpans", []):
			for span in scope_spans.get("spans", []):
				_hex_ids(span)
				for link in span.get("links", []):
					_hex_ids(link)

	return message


def _hex_ids(record: dict) -> None:
	for key in ID_KEYS:
		if key in record:
			record[key] = base64.b64decode(record[key]).hex()
