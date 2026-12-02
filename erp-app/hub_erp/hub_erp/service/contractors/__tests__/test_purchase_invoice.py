# License: MIT
"""The Purchase Invoice of a contractor's job: the check every Purchase Invoice goes through, and the Make Purchase Invoice call
of the visit. Acme Repair accepted T1 and has the Purchase Order PO-1 for it."""

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.contractors import purchase_invoice as module


class Denied(Exception):
	pass


class Invalid(Exception):
	pass


def throw(message, exc=Exception):
	raise exc(message)


def invoice(*orders, name="PINV-NEW", is_return=0):
	"""A Purchase Invoice with a line for each of `orders` (None: a line that bills no order)."""
	return SimpleNamespace(
		name=name,
		is_return=is_return,
		items=[SimpleNamespace(purchase_order=order) for order in orders],
	)


class Column:
	"""A column of `frappe.qb.DocType(...)`: the comparisons and `&` that the framework's query builder lets a query use."""

	def __eq__(self, other):
		return Column()

	def __lt__(self, other):
		return Column()

	def __and__(self, other):
		return Column()


class Table:
	def __getattr__(self, _column):
		return Column()


class Reading:
	"""`frappe.qb`'s query as the read of the invoices uses it: only the steps the framework's query builder has. `run` gives the
	names of the Purchase Invoices that bill PO-1, and tells `hooks["read"]` whether the query locks (`for_update`)."""

	def __init__(self, names, hooks):
		self.names = names
		self.hooks = hooks
		self.locking = False

	def join(self, _table):
		return self

	def on(self, _condition):
		return self

	def select(self, *_columns):
		return self

	def where(self, _condition):
		return self

	def distinct(self):
		return self

	def orderby(self, _column):
		return self

	def for_update(self):
		self.locking = True
		return self

	def run(self, pluck=None):
		self.hooks["read"](self.locking)
		return list(self.names)


@pytest.fixture
def site():
	"""PO-1 is the order of T1, which Acme Repair holds and the office approved (Completed). `site.visit` is T1's status and
	contractor; `site.billing` lists the Purchase Invoices that bill PO-1 and are not cancelled; `site.mapper` is the ERP's
	mapper, which gives `site.draft`. The person may create a Purchase Invoice and read T1."""
	visit = {"status": "Completed", "contractor": "Acme Repair"}
	billing = []
	offers = {"PO-1": SimpleNamespace(reference_name="T1", party="Acme Repair")}
	hooks = {"read": lambda locking: None}

	def get_all(doctype, filters=None, fields=None, order_by=None, limit=None, pluck=None):
		"""`get_all` of the framework version 16: it has no `for_update`, so a call with one fails as it does on a site."""
		assert doctype == "Assignment Offer"
		order = filters["purchase_order"]
		return [offers[order]] if order in offers else []

	task = mock.MagicMock(status="Completed", contractor="Acme Repair")
	draft = mock.MagicMock()
	draft.name = "PINV-2"

	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "map_order", return_value=draft) as mapper,
		mock.patch.object(module.review, "order_of", side_effect=lambda name, contractor: "PO-1") as order_of,
	):
		frappe.ValidationError = Invalid
		frappe.PermissionError = Denied
		frappe.throw.side_effect = throw
		frappe.get_all.side_effect = get_all
		frappe.qb.DocType.side_effect = lambda _doctype: Table()
		frappe.qb.from_.side_effect = lambda _table: Reading(billing, hooks)
		frappe.db.get_value.side_effect = lambda doctype, name, fields, as_dict=False, for_update=False: (
			SimpleNamespace(**visit)
		)
		frappe.get_doc.return_value = task
		yield SimpleNamespace(
			frappe=frappe,
			visit=visit,
			billing=billing,
			hooks=hooks,
			offers=offers,
			task=task,
			mapper=mapper,
			draft=draft,
			order_of=order_of,
		)


# The check on every Purchase Invoice


@pytest.mark.parametrize("status", ["Open", "Working", "Pending Review", "Overdue", "Cancelled"])
def test_an_invoice_for_a_job_the_office_has_not_approved_is_refused(site, status):
	site.visit["status"] = status

	with pytest.raises(
		Invalid, match="Purchase Order PO-1 is for visit T1, which the office has not approved"
	):
		module.check_purchase_invoice(invoice("PO-1"))


def test_an_invoice_for_an_approved_job_is_allowed(site):
	module.check_purchase_invoice(invoice("PO-1"))

	site.frappe.throw.assert_not_called()


def test_an_invoice_for_a_job_that_went_to_another_contractor_is_refused_even_when_that_one_was_approved(
	site,
):
	site.visit["contractor"] = "Beta Repair"

	with pytest.raises(Invalid, match="has not approved"):
		module.check_purchase_invoice(invoice("PO-1"))


def test_an_invoice_that_bills_no_contractor_order_is_not_checked(site):
	site.visit["status"] = "Open"

	module.check_purchase_invoice(invoice("PO-OFFICE", None))

	site.frappe.throw.assert_not_called()


def test_one_unapproved_order_among_other_orders_refuses_the_invoice(site):
	site.visit["status"] = "Pending Review"

	with pytest.raises(Invalid, match="Purchase Order PO-1"):
		module.check_purchase_invoice(invoice("PO-OFFICE", "PO-1"))


def test_a_return_invoice_is_not_checked(site):
	site.visit["status"] = "Working"

	module.check_purchase_invoice(invoice("PO-1", is_return=1))

	site.frappe.throw.assert_not_called()


# One invoice per job


def test_a_second_invoice_for_the_same_job_is_refused_and_names_the_first(site):
	site.billing.append("PINV-1")

	with pytest.raises(
		Invalid, match="Purchase Invoice PINV-1 already bills visit T1. Open it and add the lines to it"
	):
		module.check_purchase_invoice(invoice("PO-1"))


def record_lock_and_reads(site):
	"""Records the steps: each row lock, and each read of the invoices that bill PO-1 (a locking read sees the newest
	committed invoices)."""
	steps = []
	read_value = site.frappe.db.get_value.side_effect

	def get_value(doctype, name, fields, as_dict=False, for_update=False):
		if for_update:
			steps.append(f"lock {doctype} {name}")
		return read_value(doctype, name, fields, as_dict=as_dict, for_update=for_update)

	site.frappe.db.get_value.side_effect = get_value
	site.hooks["read"] = lambda locking: steps.append("lock invoices" if locking else "read invoices")
	return steps


def test_the_check_locks_the_order_before_it_looks_for_another_invoice(site):
	steps = record_lock_and_reads(site)

	module.check_purchase_invoice(invoice("PO-1"))

	assert steps == ["lock Purchase Order PO-1", "lock invoices"]


def test_the_invoice_of_the_job_can_be_saved_again(site):
	module.check_purchase_invoice(invoice("PO-1", name="PINV-1"))

	site.frappe.throw.assert_not_called()


# Make Purchase Invoice


def test_the_approved_job_gets_a_draft_invoice_from_its_order(site):
	result = module.make_purchase_invoice("T1")

	site.mapper.assert_called_once_with("PO-1")
	site.draft.insert.assert_called_once_with()
	assert result == {"purchase_invoice": "PINV-2", "made": True}


def test_make_purchase_invoice_locks_the_visit_before_its_first_read(site):
	steps = record_lock_and_reads(site)
	site.frappe.get_doc.side_effect = lambda doctype, name: (
		steps.append(f"read {doctype} {name}") or site.task
	)
	site.order_of.side_effect = lambda name, contractor: steps.append(f"order of {name}") or "PO-1"
	site.billing.append("PINV-1")

	module.make_purchase_invoice("T1")

	assert steps == ["lock Task T1", "read Task T1", "order of T1", "lock invoices"]


def test_a_job_that_has_an_invoice_opens_it_instead_of_making_a_second(site):
	site.billing.append("PINV-1")

	result = module.make_purchase_invoice("T1")

	site.mapper.assert_not_called()
	assert result == {"purchase_invoice": "PINV-1", "made": False}


@pytest.mark.parametrize("status", ["Open", "Working", "Pending Review", "Overdue"])
def test_a_job_the_office_has_not_approved_gets_no_invoice(site, status):
	site.task.status = status

	with pytest.raises(Invalid, match="T1 is not an approved contractor job"):
		module.make_purchase_invoice("T1")

	site.draft.insert.assert_not_called()


def test_a_visit_with_no_contractor_gets_no_invoice(site):
	site.task.contractor = None

	with pytest.raises(Invalid, match="T1 is not an approved contractor job"):
		module.make_purchase_invoice("T1")


def test_a_job_with_no_order_gets_no_invoice(site):
	site.order_of.side_effect = lambda name, contractor: None

	with pytest.raises(Invalid, match="T1 has no Purchase Order"):
		module.make_purchase_invoice("T1")

	site.mapper.assert_not_called()


def test_a_person_who_may_not_create_a_purchase_invoice_is_refused_before_anything_is_made(site):
	site.frappe.has_permission.side_effect = Denied

	with pytest.raises(Denied):
		module.make_purchase_invoice("T1")

	site.frappe.has_permission.assert_called_once_with("Purchase Invoice", "create", throw=True)
	site.mapper.assert_not_called()


def test_a_person_who_may_not_read_the_visit_is_refused(site):
	site.task.check_permission.side_effect = Denied

	with pytest.raises(Denied):
		module.make_purchase_invoice("T1")

	site.task.check_permission.assert_called_once_with("read")
	site.mapper.assert_not_called()
