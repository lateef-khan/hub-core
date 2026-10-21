# License: MIT
"""Restamps the Serial No after each stock movement of the serial, and drops its installation record when the
movement took the unit from the customer it was installed for (`installation.forget_if_moved`).

ERPNext writes the Serial No's status, customer and warranty dates by SQL when a Stock Ledger Entry is
submitted, and erases the dates and the customer on any move that is not a delivery. This hook runs after
that (`doc_events` run after the controller's own `on_submit`), and puts the copy of the coverage back. A
cancelled voucher makes entries of its own, so a cancel is restamped too.
"""

from erpnext.stock.serial_batch_bundle import get_serial_nos

from hub_erp.service.coverage import restamp
from hub_erp.service.installation import forget_if_moved


def restamp_moved_serials(doc, method=None) -> None:
	"""The `on_submit` hook of Stock Ledger Entry."""
	for serial_no in get_serial_nos(doc.serial_and_batch_bundle):
		restamp(serial_no)
		forget_if_moved(serial_no)
