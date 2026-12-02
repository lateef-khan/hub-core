# License: MIT
"""A small version of each picture attached to an Item, made when the picture is attached.

The Item Explorer's grid draws the small version, so a page of rows does not download the full pictures (Monday and
Odoo do the same). The small version fits a 128 px box, its name is a hash of the File's id, and its URL is
`File.thumbnail_url`. It has the same scope as the original:

- a public picture's small version is on the site's public files folder, as the framework's own `File.make_thumbnail` does,
  and the framework deletes it with the File;
- a private picture's small version is on the site's private files folder. The framework serves `/private/files/` only for a
  File that has that exact `file_url`, so its URL is the call `get_thumbnail`, which sends it only to a user who may
  read the File. `remove_private_thumbnail` deletes it with the File.

When a File turns private or public, `rescope_thumbnail` makes its small version again in the new scope.

The original may be on the site's disk or in S3 (`erpnext_s3_integration`, `file_url` starting `/s3/`). The framework's own
`make_thumbnail` cannot read an S3 picture, so this reads the bytes itself.

`make_thumbnail(file_name)` is plain: a script can call it for the pictures that were attached before this existed.
"""

import hashlib
import io
import os

import frappe
from PIL import Image, ImageOps

from hub_erp.item_explorer.items import ITEM, PICTURE_EXTENSIONS
from hub_erp.shared.merged_jobs import run_soon

# The box the small version fits in, in pixels: a fixed size, as Odoo makes its 128 px images.
THUMBNAIL_SIZE = 128
SUFFIX = "_small"
# SVG is a drawing, not pixels: the grid draws it as it is. Pillow cannot read it anyway.
RASTER_EXTENSIONS = PICTURE_EXTENSIONS - {".svg"}
S3_PREFIX = "/s3/"
LOCAL_PREFIXES = ("/files/", "/private/files/")
SMALL_EXTENSIONS = (".jpg", ".png")
JOB = "hub_erp.item_explorer.thumbnails.make_queued_thumbnail"
PRIVATE_URL = "/api/method/hub_erp.item_explorer.api.get_thumbnail?file="


def is_item_picture(file) -> bool:
	"""True when `file` is a picture Pillow can read, attached to an Item."""
	if file.is_folder or file.attached_to_doctype != ITEM or not file.attached_to_name:
		return False
	return os.path.splitext(file.file_name or file.file_url or "")[1].lower() in RASTER_EXTENSIONS


def queue_thumbnail(file, method=None) -> None:
	"""The File `after_insert` hook: queues the small version of a picture attached to an Item. A merged job
	(`shared/merged_jobs.py`), after the upload's commit, so the upload never waits for it and a burst of uploads
	shares one running job and one waiting job."""
	if is_item_picture(file):
		run_soon(JOB, [file.name], "short")


def make_queued_thumbnail(file_name: str, notes: list[str]) -> None:
	"""The merged job's work for one File."""
	make_thumbnail(file_name)


def make_thumbnail(file_name: str, force: bool = False) -> str:
	"""Makes the small version of the File `file_name` and sets its `thumbnail_url`. Returns that URL, or "" when
	the File is not a picture of an Item, or its bytes cannot be read as a picture. Does nothing, and returns the URL
	it has, when the File already has a small version that is on the disk (unless `force`)."""
	if not frappe.db.exists("File", file_name):
		return ""
	file = frappe.get_doc("File", file_name)
	if not is_item_picture(file):
		return ""
	if file.thumbnail_url and not force and _has_small_version(file):
		return file.thumbnail_url
	content = read_original(file)
	small = shrink(content) if content else None
	if small is None:
		return ""
	data, extension = small
	if file.is_private:
		path = _private_path(file, extension)
		url = PRIVATE_URL + file.name
	else:
		url = f"/files/{_stem(file)}{SUFFIX}{extension}"
		path = _path(url)
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "wb") as out:
		out.write(data)
	file.db_set("thumbnail_url", url, update_modified=False)
	return url


def private_thumbnail(file) -> str | None:
	"""The path of the small version of the private File `file` on the site's disk, or None when it has none."""
	if not file.is_private:
		return None
	return next(
		(path for path in (_private_path(file, ext) for ext in SMALL_EXTENSIONS) if os.path.exists(path)),
		None,
	)


def remove_private_thumbnail(file, method=None) -> None:
	"""The File `on_trash` hook: deletes the small version of a private picture, which the framework's own delete of
	`thumbnail_url` cannot find."""
	for extension in SMALL_EXTENSIONS:
		path = _private_path(file, extension)
		if os.path.exists(path):
			os.remove(path)


def rescope_thumbnail(file, method=None) -> None:
	"""The File `on_update` hook: when a File turns private or public, deletes the small version in the old scope of
	each picture of an Item that shares its content (the framework moves those Files with it, with no hook) and queues one in
	the new, so a small version never has a wider scope than its picture."""
	before = file.get_doc_before_save()
	if before is None or bool(before.is_private) == bool(file.is_private):
		return
	if is_item_picture(file):
		_drop_small_version(file, file.is_private)
		file.db_set("thumbnail_url", "", update_modified=False)
		queue_thumbnail(file)
	if not file.content_hash:
		return
	for other in frappe.get_all(
		"File",
		filters={"content_hash": file.content_hash, "name": ["!=", file.name]},
		fields=[
			"name",
			"is_folder",
			"attached_to_doctype",
			"attached_to_name",
			"file_name",
			"file_url",
			"thumbnail_url",
		],
	):
		if is_item_picture(other):
			_drop_small_version(other, file.is_private)
			frappe.db.set_value("File", other.name, "thumbnail_url", "", update_modified=False)
			queue_thumbnail(other)


def _drop_small_version(file, now_private) -> None:
	if not now_private:
		remove_private_thumbnail(file)
	elif (file.thumbnail_url or "").startswith("/files/") and os.path.exists(_path(file.thumbnail_url)):
		os.remove(_path(file.thumbnail_url))


def read_original(file) -> bytes | None:
	"""The bytes of the File's picture, from S3 or the site's disk. None when it is elsewhere or not there.

	Not `File.get_content`: it decodes what looks like text, and a picture can pass for text."""
	url = file.file_url or ""
	if url.startswith(S3_PREFIX):
		from erpnext_s3_integration.s3_client import S3Client

		return S3Client().download_as_stream(url[len(S3_PREFIX) :]).read()
	if url.startswith(LOCAL_PREFIXES):
		try:
			with open(file.get_full_path(), "rb") as source:
				return source.read()
		except OSError:
			return None
	return None


def shrink(content: bytes) -> tuple[bytes, str] | None:
	"""`content` as a picture that fits `THUMBNAIL_SIZE`: its bytes and the extension (".png" when the picture has
	see-through parts, else ".jpg"). None when Pillow cannot read it."""
	try:
		image = Image.open(io.BytesIO(content))
		image.draft(
			"RGB", (THUMBNAIL_SIZE * 2, THUMBNAIL_SIZE * 2)
		)  # JPEG: decodes at a fraction of the size
		image = ImageOps.exif_transpose(image)
		image.thumbnail((THUMBNAIL_SIZE, THUMBNAIL_SIZE), Image.Resampling.LANCZOS)
		out = io.BytesIO()
		if image.has_transparency_data:
			image.convert("RGBA").save(out, "PNG", optimize=True)
			return out.getvalue(), ".png"
		image.convert("RGB").save(out, "JPEG", quality=80, optimize=True)
		return out.getvalue(), ".jpg"
	except OSError, ValueError, Image.DecompressionBombError:
		return None


def _stem(file) -> str:
	return hashlib.sha256(file.name.encode()).hexdigest()[:24]


def _has_small_version(file) -> bool:
	if file.is_private:
		return file.thumbnail_url == PRIVATE_URL + file.name and private_thumbnail(file) is not None
	return file.thumbnail_url.startswith("/files/") and os.path.exists(_path(file.thumbnail_url))


def _private_path(file, extension: str) -> str:
	return frappe.get_site_path("private", "files", f"{_stem(file)}{SUFFIX}{extension}")


def _path(url: str) -> str:
	return frappe.get_site_path("public", url.lstrip("/"))
