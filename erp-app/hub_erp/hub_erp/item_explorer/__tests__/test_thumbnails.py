# License: MIT

import io
from types import SimpleNamespace
from unittest import mock

import pytest
from PIL import Image

from hub_erp.item_explorer import thumbnails as module


def picture(width, height, mode="RGB", fmt="PNG") -> bytes:
	out = io.BytesIO()
	Image.new(mode, (width, height), "red").save(out, fmt)
	return out.getvalue()


def attached_file(**values):
	return SimpleNamespace(
		**{
			"name": "f1",
			"is_folder": 0,
			"is_private": 0,
			"content_hash": None,
			"attached_to_doctype": "Item",
			"attached_to_name": "BOLT",
			"file_name": "bolt.png",
			"file_url": "/s3/public/bolt.png",
			"thumbnail_url": None,
			"db_set": mock.Mock(),
			**values,
		}
	)


def test_a_wide_picture_is_shrunk_to_fit_128_pixels_and_keeps_its_shape():
	data, extension = module.shrink(picture(1000, 500))
	assert extension == ".jpg"
	assert Image.open(io.BytesIO(data)).size == (128, 64)


def test_a_small_picture_is_not_made_bigger():
	data, _ = module.shrink(picture(40, 30))
	assert Image.open(io.BytesIO(data)).size == (40, 30)


def test_a_picture_with_see_through_parts_stays_a_png():
	data, extension = module.shrink(picture(300, 300, mode="RGBA"))
	assert extension == ".png"
	assert Image.open(io.BytesIO(data)).format == "PNG"


def test_bytes_that_are_not_a_picture_give_nothing():
	assert module.shrink(b"%PDF-1.7 not a picture") is None


@pytest.mark.parametrize(
	("values", "expected"),
	[
		({}, True),
		({"file_name": "PHOTO.JPG"}, True),
		({"file_name": "logo.svg"}, False),
		({"file_name": "drawing.pdf"}, False),
		({"attached_to_doctype": "BOM"}, False),
		({"attached_to_name": None}, False),
		({"is_folder": 1}, False),
	],
)
def test_only_a_raster_picture_attached_to_an_item_gets_a_small_version(values, expected):
	assert module.is_item_picture(attached_file(**values)) is expected


def test_attaching_a_picture_to_an_item_queues_the_job_after_the_commit():
	with mock.patch.object(module, "frappe") as frappe:
		module.queue_thumbnail(attached_file())
	frappe.enqueue.assert_called_once_with(
		module.JOB, queue="short", enqueue_after_commit=True, file_name="f1"
	)


def test_attaching_anything_else_queues_nothing():
	with mock.patch.object(module, "frappe") as frappe:
		module.queue_thumbnail(attached_file(file_name="manual.pdf"))
		module.queue_thumbnail(attached_file(attached_to_doctype="Customer"))
	frappe.enqueue.assert_not_called()


def test_a_picture_in_s3_is_read_through_the_s3_client_and_its_small_version_is_written_to_public_files(
	tmp_path,
):
	file = attached_file()
	stream = mock.Mock()
	stream.read.return_value = picture(800, 800)
	s3_module = mock.Mock()
	s3_module.S3Client.return_value.download_as_stream.return_value = stream
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.dict("sys.modules", {"erpnext_s3_integration.s3_client": s3_module}),
	):
		frappe.db.exists.return_value = True
		frappe.get_doc.return_value = file
		frappe.get_site_path.side_effect = lambda *parts: str(tmp_path.joinpath(*parts))
		url = module.make_thumbnail("f1")
	s3_module.S3Client.return_value.download_as_stream.assert_called_once_with("public/bolt.png")
	assert url.startswith("/files/") and url.endswith("_small.jpg")
	assert (
		"bolt" not in url
	)  # the name is a hash: the URL of a private picture's small version cannot be guessed
	assert Image.open(tmp_path / "public" / url.lstrip("/")).size == (128, 128)
	file.db_set.assert_called_once_with("thumbnail_url", url, update_modified=False)


def test_a_file_that_has_its_small_version_on_disk_is_left_alone_unless_forced(tmp_path):
	(tmp_path / "public" / "files").mkdir(parents=True)
	(tmp_path / "public" / "files" / "old_small.jpg").write_bytes(b"x")
	file = attached_file(thumbnail_url="/files/old_small.jpg")
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "read_original", return_value=picture(500, 500)) as read,
	):
		frappe.db.exists.return_value = True
		frappe.get_doc.return_value = file
		frappe.get_site_path.side_effect = lambda *parts: str(tmp_path.joinpath(*parts))
		assert module.make_thumbnail("f1") == "/files/old_small.jpg"
		read.assert_not_called()
		module.make_thumbnail("f1", force=True)
		read.assert_called_once()


def test_a_file_that_is_gone_or_unreadable_sets_no_small_version():
	file = attached_file()
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "read_original", return_value=b"not a picture"),
	):
		frappe.db.exists.side_effect = [False, True]
		assert module.make_thumbnail("gone") == ""
		frappe.get_doc.return_value = file
		assert module.make_thumbnail("f1") == ""
	file.db_set.assert_not_called()


def make_with_s3(tmp_path, file):
	stream = mock.Mock()
	stream.read.return_value = picture(800, 800)
	s3_module = mock.Mock()
	s3_module.S3Client.return_value.download_as_stream.return_value = stream
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.dict("sys.modules", {"erpnext_s3_integration.s3_client": s3_module}),
	):
		frappe.db.exists.return_value = True
		frappe.get_doc.return_value = file
		frappe.get_site_path.side_effect = lambda *parts: str(tmp_path.joinpath(*parts))
		return module.make_thumbnail(file.name)


def test_a_private_picture_gets_its_small_version_in_private_files_behind_the_checked_call(tmp_path):
	file = attached_file(is_private=1, file_url="/s3/private/bolt.png")
	url = make_with_s3(tmp_path, file)
	assert url == "/api/method/hub_erp.item_explorer.api.get_thumbnail?file=f1"
	assert not (tmp_path / "public").exists()
	(small,) = (tmp_path / "private" / "files").iterdir()
	assert small.name.endswith("_small.jpg") and "bolt" not in small.name
	assert Image.open(small).size == (128, 128)
	file.db_set.assert_called_once_with("thumbnail_url", url, update_modified=False)


def test_a_private_picture_with_a_public_small_version_gets_a_private_one(tmp_path):
	(tmp_path / "public" / "files").mkdir(parents=True)
	(tmp_path / "public" / "files" / "old_small.jpg").write_bytes(b"x")
	file = attached_file(is_private=1, thumbnail_url="/files/old_small.jpg")
	assert make_with_s3(tmp_path, file) == "/api/method/hub_erp.item_explorer.api.get_thumbnail?file=f1"


def test_a_private_picture_that_has_its_small_version_is_left_alone(tmp_path):
	file = attached_file(is_private=1)
	url = make_with_s3(tmp_path, file)
	file.thumbnail_url = url
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "read_original") as read,
	):
		frappe.db.exists.return_value = True
		frappe.get_doc.return_value = file
		frappe.get_site_path.side_effect = lambda *parts: str(tmp_path.joinpath(*parts))
		assert module.make_thumbnail("f1") == url
	read.assert_not_called()


def test_a_private_small_version_is_found_and_deleted_with_its_file_and_a_public_one_is_not_served(tmp_path):
	private = attached_file(is_private=1)
	make_with_s3(tmp_path, private)
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_site_path.side_effect = lambda *parts: str(tmp_path.joinpath(*parts))
		found = module.private_thumbnail(private)
		assert found and found.startswith(str(tmp_path / "private" / "files"))
		assert module.private_thumbnail(attached_file(is_private=0)) is None
		module.remove_private_thumbnail(private)
		assert module.private_thumbnail(private) is None
		module.remove_private_thumbnail(attached_file(name="never_made"))


def turned(tmp_path, file, was_private, sharing=()):
	file.get_doc_before_save = lambda: SimpleNamespace(is_private=was_private)
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_site_path.side_effect = lambda *parts: str(tmp_path.joinpath(*parts))
		frappe.get_all.return_value = list(sharing)
		module.rescope_thumbnail(file)
	return frappe


def test_a_picture_that_turns_private_loses_its_public_small_version_and_gets_a_private_one(tmp_path):
	public = attached_file()
	url = make_with_s3(tmp_path, public)
	public.is_private = 1
	public.thumbnail_url = url
	frappe = turned(tmp_path, public, was_private=0)
	assert not (tmp_path / "public" / url.lstrip("/")).exists()
	public.db_set.assert_called_with("thumbnail_url", "", update_modified=False)
	frappe.enqueue.assert_called_once_with(
		module.JOB, queue="short", enqueue_after_commit=True, file_name="f1"
	)


def test_a_picture_that_turns_public_loses_its_private_small_version_and_gets_a_public_one(tmp_path):
	private = attached_file(is_private=1)
	private.thumbnail_url = make_with_s3(tmp_path, private)
	private.is_private = 0
	frappe = turned(tmp_path, private, was_private=1)
	assert list((tmp_path / "private" / "files").iterdir()) == []
	private.db_set.assert_called_with("thumbnail_url", "", update_modified=False)
	frappe.enqueue.assert_called_once_with(
		module.JOB, queue="short", enqueue_after_commit=True, file_name="f1"
	)


def test_a_save_that_keeps_the_scope_or_a_new_file_queues_nothing(tmp_path):
	frappe = turned(tmp_path, attached_file(), was_private=0)
	frappe.enqueue.assert_not_called()
	new = attached_file(is_private=1, get_doc_before_save=lambda: None)
	with mock.patch.object(module, "frappe") as frappe:
		module.rescope_thumbnail(new)
	frappe.enqueue.assert_not_called()
	new.db_set.assert_not_called()


def test_pictures_sharing_the_content_of_a_file_that_turns_private_lose_their_public_small_version(tmp_path):
	first = attached_file(content_hash="h1")
	second = attached_file(name="f2", attached_to_name="NUT", content_hash="h1")
	first_url = make_with_s3(tmp_path, first)
	second_url = make_with_s3(tmp_path, second)
	first.is_private, first.thumbnail_url = 1, first_url
	second.thumbnail_url = second_url
	frappe = turned(tmp_path, first, was_private=0, sharing=[second])
	assert not (tmp_path / "public" / second_url.lstrip("/")).exists()
	frappe.get_all.assert_called_once()
	assert frappe.get_all.call_args.kwargs["filters"] == {"content_hash": "h1", "name": ["!=", "f1"]}
	frappe.db.set_value.assert_called_once_with("File", "f2", "thumbnail_url", "", update_modified=False)
	assert [c.kwargs["file_name"] for c in frappe.enqueue.call_args_list] == ["f1", "f2"]


def test_pictures_sharing_the_content_of_a_file_that_turns_public_lose_their_private_small_version(tmp_path):
	first = attached_file(is_private=1, content_hash="h1", attached_to_doctype="BOM")
	second = attached_file(name="f2", is_private=1, content_hash="h1")
	second.thumbnail_url = make_with_s3(tmp_path, second)
	first.is_private = 0
	frappe = turned(tmp_path, first, was_private=1, sharing=[second])
	assert list((tmp_path / "private" / "files").iterdir()) == []
	frappe.db.set_value.assert_called_once_with("File", "f2", "thumbnail_url", "", update_modified=False)
	assert [c.kwargs["file_name"] for c in frappe.enqueue.call_args_list] == ["f2"]
