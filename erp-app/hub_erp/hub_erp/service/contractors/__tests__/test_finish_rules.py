# License: MIT

from unittest import mock

import pytest

from hub_erp.service.contractors import finish_rules as module

# The first bytes of each format, from its specification: JPEG (ITU T.81, start of image then a marker), PNG (the 8-byte
# signature, RFC 2083), HEIC (an ISO base media file: box size, "ftyp", the brand).
JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
HEIC = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic"
HEIF_MIF1 = b"\x00\x00\x00\x1cftypmif1\x00\x00\x00\x00mif1heic"
GIF = b"GIF89a\x01\x00\x01\x00"
PDF = b"%PDF-1.7\n"
AVIF = b"\x00\x00\x00\x1cftypavif\x00\x00\x00\x00avifmif1"


@pytest.fixture(autouse=True)
def translated():
	with mock.patch.object(module, "_", side_effect=lambda text: text):
		yield


@pytest.mark.parametrize("hours", [0.25, 0.5, 1, 1.75, 8, 23.75, 24])
def test_hours_on_site_in_quarter_hours_up_to_a_day_are_fine(hours):
	assert module.hours_error(hours) is None


@pytest.mark.parametrize("hours", [None, 0, -1, 0.1, 1.3, 24.25, 25, 100])
def test_no_hours_none_or_less_than_none_off_the_quarter_hour_or_over_a_day_are_refused(hours):
	assert "Hours on site" in module.hours_error(hours)


def test_the_customer_signs_with_a_name_and_a_drawing():
	assert module.signature_error(False, "", "Jane Alvarez", "data:image/png;base64,AAA") is None


@pytest.mark.parametrize(
	("signed_by", "signature", "problem"),
	[
		("", "data:image/png;base64,AAA", "Write the customer's name."),
		("Jane Alvarez", "", "The customer must sign."),
		("", "", "Write the customer's name."),
	],
)
def test_a_customer_who_was_there_needs_a_name_and_a_signature(signed_by, signature, problem):
	assert module.signature_error(False, "", signed_by, signature) == problem


def test_a_customer_who_was_not_there_needs_a_reason_and_no_signature():
	assert module.signature_error(True, "Left the key with a neighbour", "", "") is None
	assert module.signature_error(True, "", "", "") == "Say why the customer was not there."


@pytest.mark.parametrize(
	("content", "kind"),
	[
		(JPEG, "JPEG"),
		(PNG, "PNG"),
		(HEIC, "HEIC"),
		(HEIF_MIF1, "HEIC"),
		(GIF, None),
		(PDF, None),
		(AVIF, None),
		(b"", None),
	],
)
def test_a_picture_is_a_jpeg_png_or_heic_by_its_first_bytes(content, kind):
	assert module.image_kind(content) == kind


@pytest.mark.parametrize(
	("file_name", "content"),
	[
		("belt.jpg", JPEG),
		("belt.JPEG", JPEG),
		("belt.png", PNG),
		("IMG_0042.HEIC", HEIC),
		("IMG_0042.heif", HEIC),
	],
)
def test_a_picture_of_a_right_kind_with_its_own_extension_is_accepted(file_name, content):
	assert module.photo_error(file_name, content, 0) is None


@pytest.mark.parametrize(
	("file_name", "content"),
	[
		# A PDF or a GIF with a picture's name, and a picture with the wrong name or none.
		("belt.jpg", PDF),
		("belt.png", GIF),
		("belt.png", JPEG),
		("belt.pdf", JPEG),
		("belt", JPEG),
		("belt.jpg", b""),
	],
)
def test_anything_that_is_not_a_picture_of_its_extensions_kind_is_refused(file_name, content):
	assert module.photo_error(file_name, content, 0) == "A photo must be a JPEG, PNG or HEIC picture."


def test_a_job_takes_ten_photos_and_refuses_the_eleventh():
	assert module.photo_error("belt.jpg", JPEG, 9) is None
	assert module.photo_error("belt.jpg", JPEG, 10) == "A job has at most 10 photos."


def test_a_photo_may_be_ten_megabytes_and_not_a_byte_more():
	assert module.photo_error("belt.jpg", JPEG + b"\x00" * (10 * 1024 * 1024 - len(JPEG)), 0) is None
	assert module.photo_error("belt.jpg", JPEG + b"\x00" * (10 * 1024 * 1024 - len(JPEG) + 1), 0) == (
		"A photo may be at most 10 MB."
	)
