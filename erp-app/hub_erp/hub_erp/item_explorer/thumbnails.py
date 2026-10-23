# License: MIT
"""A small version of each picture attached to an Item, made when the picture is attached.

The Item Explorer's grid draws the small version, so a page of rows does not download the full pictures (Monday and
Odoo do the same). The small version fits a 128 px box and is stored on the site's public files folder, as Frappe's
own `File.make_thumbnail` does, and its URL is `File.thumbnail_url`. Frappe deletes it with the File.

Its name is a hash of the File's id, so the URL cannot be guessed. That matters for the small version of a private
picture: Frappe serves `/private/files/` only for a File that has that exact `file_url`, so a small version cannot
live there. It is the one place where a private picture shows in public, at 128 px, behind a name nobody can guess.

The original may be on the site's disk or in S3 (`erpnext_s3_integration`, `file_url` starting `/s3/`). Frappe's own
`make_thumbnail` cannot read an S3 picture, so this reads the bytes itself.

`make_thumbnail(file_name)` is plain: a script can call it for the pictures that were attached before this existed.
"""

import hashlib
import io
import os

import frappe
from PIL import Image, ImageOps

from hub_erp.item_explorer.items import ITEM, PICTURE_EXTENSIONS

# The box the small version fits in, in pixels: a fixed size, as Odoo makes its 128 px images.
THUMBNAIL_SIZE = 128
SUFFIX = "_small"
# SVG is a drawing, not pixels: the grid draws it as it is. Pillow cannot read it anyway.
RASTER_EXTENSIONS = PICTURE_EXTENSIONS - {".svg"}
S3_PREFIX = "/s3/"
LOCAL_PREFIXES = ("/files/", "/private/files/")
JOB = "hub_erp.item_explorer.thumbnails.make_thumbnail"


def is_item_picture(file) -> bool:
	"""True when `file` is a picture Pillow can read, attached to an Item."""
	if file.is_folder or file.attached_to_doctype != ITEM or not file.attached_to_name:
		return False
	return os.path.splitext(file.file_name or file.file_url or "")[1].lower() in RASTER_EXTENSIONS


def queue_thumbnail(file, method=None) -> None:
	"""The File `after_insert` hook: queues the small version of a picture attached to an Item. A background job,
	after the upload's commit, so the upload never waits for it."""
	if is_item_picture(file):
		frappe.enqueue(JOB, queue="short", enqueue_after_commit=True, file_name=file.name)


def make_thumbnail(file_name: str, force: bool = False) -> str:
	"""Makes the small version of the File `file_name` and sets its `thumbnail_url`. Returns that URL, or "" when
	the File is not a picture of an Item, or its bytes cannot be read as a picture. Does nothing, and returns the URL
	it has, when the File already has a small version that is on the disk (unless `force`)."""
	if not frappe.db.exists("File", file_name):
		return ""
	file = frappe.get_doc("File", file_name)
	if not is_item_picture(file):
		return ""
	if file.thumbnail_url and not force and os.path.exists(_path(file.thumbnail_url)):
		return file.thumbnail_url
	content = read_original(file)
	small = shrink(content) if content else None
	if small is None:
		return ""
	data, extension = small
	url = f"/files/{_stem(file)}{SUFFIX}{extension}"
	path = _path(url)
	os.makedirs(os.path.dirname(path), exist_ok=True)
	with open(path, "wb") as out:
		out.write(data)
	file.db_set("thumbnail_url", url, update_modified=False)
	return url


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


def _path(url: str) -> str:
	return frappe.get_site_path("public", url.lstrip("/"))
