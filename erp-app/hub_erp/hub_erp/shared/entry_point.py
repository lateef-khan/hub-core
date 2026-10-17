# License: MIT

import functools
import sys
import traceback

import frappe

from hub_erp.shared.types.setup_error import SetupError


def entry_point(function):
	"""Wraps a function that `bench execute` runs, so a failure shows its real message.

	bench hides the real error of a function that raises (it retries the dotted name as an
	expression and reports a NameError). This prints the error to stderr, undoes the unsaved
	changes, and ends the process with status 1. It runs the function as Administrator.
	"""

	@functools.wraps(function)
	def run(*args, **kwargs):
		try:
			frappe.set_user("Administrator")
			return function(*args, **kwargs)
		except SetupError as error:
			frappe.db.rollback()
			print(f"Stopped: {error}", file=sys.stderr)
			raise SystemExit(1) from None
		except Exception:  # noqa: BLE001 - every failure must print its traceback and exit 1
			frappe.db.rollback()
			traceback.print_exc()
			raise SystemExit(1) from None

	return run
