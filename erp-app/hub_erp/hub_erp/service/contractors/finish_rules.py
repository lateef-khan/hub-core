# License: MIT
"""The rules of a contractor's Finish form and of a job photo. No framework here but the translation, so they can be
tested without a site.

- Review: the office reviews a finished job within `REVIEW_DAYS` days.
- Hours on site: more than none, not more than a day, in steps of a quarter hour.
- The customer's signature: the name and the drawing, unless the customer was not there and the form says why.
- A photo: a JPEG, a PNG or a HEIC (read from the file's first bytes, not from what the browser says it is), with a
  matching file extension, at most `MAX_PHOTO_BYTES`, and at most `MAX_PHOTOS` on one job.
"""

from datetime import date, timedelta

from frappe import _

HOURS_STEP = 0.25
MAX_HOURS = 24

# The office's review of a finished job is due this many days after the finish day (the Task's Review Date).
REVIEW_DAYS = 3

MAX_PHOTOS = 10
MAX_PHOTO_BYTES = 10 * 1024 * 1024

JPEG = "JPEG"
PNG = "PNG"
HEIC = "HEIC"
EXTENSIONS = {JPEG: ("jpg", "jpeg"), PNG: ("png",), HEIC: ("heic", "heif")}

JPEG_START = b"\xff\xd8\xff"
PNG_START = b"\x89PNG\r\n\x1a\n"
# A HEIC file is an ISO base media file: a box size, "ftyp", then the brand (ISO/IEC 23008-12).
HEIC_BRANDS = (b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1")


def review_due(finished_on: date) -> date:
	"""The day the office should have reviewed a job that was finished on `finished_on`."""
	return finished_on + timedelta(days=REVIEW_DAYS)


def hours_error(hours: float | None) -> str | None:
	"""What is wrong with the hours on site, or None."""
	if hours is None or hours <= 0 or hours > MAX_HOURS or (hours / HOURS_STEP) % 1:
		return _("Hours on site: more than 0 and at most {0}, in steps of {1}.").format(MAX_HOURS, HOURS_STEP)
	return None


def signature_error(not_present: bool, reason: str, signed_by: str, signature: str) -> str | None:
	"""What is missing from the customer's signature, or None. A customer who was not there needs a reason and no
	signature."""
	if not_present:
		return None if reason else _("Say why the customer was not there.")
	if not signed_by:
		return _("Write the customer's name.")
	if not signature:
		return _("The customer must sign.")
	return None


def image_kind(content: bytes) -> str | None:
	"""JPEG, PNG or HEIC from the first bytes of the file; None for anything else."""
	if content.startswith(JPEG_START):
		return JPEG
	if content.startswith(PNG_START):
		return PNG
	if content[4:8] == b"ftyp" and content[8:12] in HEIC_BRANDS:
		return HEIC
	return None


def photo_error(file_name: str, content: bytes, photos_on_job: int) -> str | None:
	"""Why the photo may not be added to the job, or None."""
	if photos_on_job >= MAX_PHOTOS:
		return _("A job has at most {0} photos.").format(MAX_PHOTOS)
	if len(content) > MAX_PHOTO_BYTES:
		return _("A photo may be at most {0} MB.").format(MAX_PHOTO_BYTES // (1024 * 1024))
	kind = image_kind(content)
	extension = file_name.rsplit(".", 1)[-1].lower() if "." in file_name else ""
	if not kind or extension not in EXTENSIONS[kind]:
		return _("A photo must be a JPEG, PNG or HEIC picture.")
	return None
