# License: MIT
"""Deletes the copy on the site's disk of a File that the S3 app moved to S3.

The S3 app (`erpnext_s3_integration`) saves a new File's bytes with the framework's `write_file` hook, so they go to S3
and the framework writes no copy to the site's `private/files` (or `public/files`). One case is left: a File made with
the local path of a file already on the disk and new content goes to S3, and the S3 app leaves the file at that path.
No File row has that path any more, so nothing ever deletes it, and the site's daily backup tars it. Older versions of
the S3 app uploaded in a File `before_insert` hook, after the framework had written its own copy, and left that copy
too: on 2026-10-24 prod had 3,013 such copies, 4.1 GB, every one also in S3.

`DropsLocalCopy`, mixed into File by hooks.py, notes the local paths of an insert. When the File is on S3 after its
insert, it deletes each of them after the commit, unless a File row has that path. A private path with no row is
never served (the framework serves `/private/files/` only for a File with that `file_url`), so it goes, also when the File was
given it. A public path with no row may still be linked from a page, so only the one this insert wrote goes. A
rollback deletes nothing here: the framework deletes its own new file then.
"""

import functools
import os
from urllib.parse import unquote

import frappe

S3_PREFIX = "/s3/"
PRIVATE_PREFIX = "/private/files/"
PUBLIC_PREFIX = "/files/"


def leftovers(given: str | None, written: str | None) -> list[str]:
	"""The local paths an insert leaves when its File goes to S3: `written`, the one the framework gave the File in its
	`before_insert`, and `given`, the one the File came with, when it is private."""
	paths = []
	if _is_local(written) and written != given:
		paths.append(written)
	if _is_local(given) and given.startswith(PRIVATE_PREFIX):
		paths.append(given)
	return paths


def drop_unused(file_url: str) -> None:
	"""Deletes the file at the local `file_url` when no File row has that URL."""
	if frappe.db.exists("File", {"file_url": file_url}):
		return
	scope, prefix = (
		("private", PRIVATE_PREFIX) if file_url.startswith(PRIVATE_PREFIX) else ("public", PUBLIC_PREFIX)
	)
	path = frappe.get_site_path(scope, "files", *file_url.removeprefix(prefix).split("/"))
	if os.path.isfile(path):
		os.remove(path)


def _is_local(file_url: str | None) -> bool:
	return (
		bool(file_url)
		and file_url.startswith((PRIVATE_PREFIX, PUBLIC_PREFIX))
		and ".." not in file_url.split("/")
	)


class DropsLocalCopy:
	"""A mixin for File (`extend_doctype_class` in hooks.py): no copy on the disk of a File that is on S3."""

	def before_insert(self):
		given = unquote(self.file_url) if self.file_url else None
		super().before_insert()
		self._local_copies = leftovers(given, self.file_url)

	def after_insert(self):
		super().after_insert()
		if (self.file_url or "").startswith(S3_PREFIX):
			for file_url in getattr(self, "_local_copies", ()):
				frappe.db.after_commit.add(functools.partial(drop_unused, file_url))
