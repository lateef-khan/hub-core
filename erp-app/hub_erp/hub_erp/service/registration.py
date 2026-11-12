# License: MIT
"""Register a serial: the Serial No of a customer's unit and its coverage, made in one step.

The Register dialog of the case screen (`public/js/register_serial.js`) calls these. The person who takes a call
registers a unit the company never delivered, such as one a dealer sold: today that is two forms and two people.

- `register_serial` makes the Serial No for the customer, and a Warranty Coverage from the day it was bought, in one
  transaction. A serial that exists with no owner (it left the factory, or went to a dealer) is taken over by the
  customer, and so is one owned by a dealer (a Customer of the dealer group): the dealer moves to the unit's "Sold
  Through" and stays there. A serial that belongs to another customer, is another model, or is still in the company's
  stock (it has a warehouse), is refused.
  An optional private file (the proof of purchase) is kept as a "Proof of purchase" attachment of the Warranty Coverage, or of
  the Serial No when the model gives no coverage.
- `registrable_items` is the Item field's list: the Items a customer can register a unit of (`rule.is_registrable`). A new
  serial's Item must be one; a serial that exists keeps its own Item, whatever it is.
- `item_of_serial` is the Item of a serial that exists, so the dialog fills the Item by itself.
- `can_take_over_many` says which serials of a list exist and can be taken over, by the rule above (one helper,
  `_take_over_refusal`, that `register_serial` uses too). The Pick window of a case asks it once for the rows a search found,
  to show "Register" on each.
- `unit_notes` is what the dialog shows of a serial as soon as it is typed, in the unit area before the Use: for a serial that
  exists, who sold it ("Sold through": the unit's `dealer`, or the dealer that owns it) and "Shipped on", and a warning when the
  day bought is before it shipped (a warning only: a caller's dates are rough).
- `uses_of` is the uses the Item's warranty terms name (`terms.py`). With two or more, the dialog asks "Use", and
  `register_serial` needs one of them.
- `preview` is the coverage view the dialog shows before saving: what the Item's terms give each component, for the use, from
  the day bought.
- `extra_fields` lists the Serial No fields a company added and marked Mandatory or "Allow in Quick Entry", which the
  dialog shows too.
"""

from datetime import date
from itertools import islice
from types import SimpleNamespace

import frappe
from frappe import _
from frappe.desk.reportview import get_match_cond
from frappe.model import no_value_fields, table_fields
from frappe.utils import formatdate, getdate, nowdate

from hub_erp.service import claims, coverage, rule, terms
from hub_erp.service.dealers import shipment
from hub_erp.service.dealers.settings import is_dealer
from hub_erp.search import engine
from hub_erp.shared.like import like_contains

SERIAL_NO = "Serial No"
WARRANTY_COVERAGE = "Warranty Coverage"
# The File Document Type `typed_attachments/apply.py` makes for the receipt.
PROOF_OF_PURCHASE = "Proof of purchase"
# What the dialog asks for itself (or sets), so it never lists them again as a company's field.
OWN_FIELDS = ("serial_no", "item_code", "customer", "company")

# A warranty term of the Item that gives something.
HAS_TERMS = """EXISTS (
	SELECT 1 FROM `tabItem Warranty Term` term
	WHERE term.parent = `tabItem`.name AND term.parenttype = 'Item' AND term.parentfield = 'warranty_terms'
		AND (term.lifetime = 1 OR term.days > 0)
)"""
# The Items that can be registrable, by the cheap part of the rule: the exact rule (`rule.is_registrable`) decides
# after, because the warranty period is text.
REGISTRABLE_QUERY = """
SELECT `tabItem`.name, `tabItem`.item_name, {fields}, {has_terms} AS has_warranty_terms
FROM `tabItem`
WHERE `tabItem`.disabled = 0 AND `tabItem`.has_variants = 0 AND `tabItem`.is_warranty_plan = 0
	AND (
		`tabItem`.has_serial_no = 1
		OR IFNULL(TRIM(`tabItem`.warranty_period), '') != ''
		OR {has_terms}
	)
	{conditions}
	{match_conditions}
ORDER BY `tabItem`.name
LIMIT %(limit)s OFFSET %(offset)s
"""


def is_extra_field(field) -> bool:
	"""A Serial No field a company added to the dialog: Mandatory or "Allow in Quick Entry", that a person may type
	(not hidden, read-only, a layout field or a table, and on the first permission level)."""
	if field.fieldname in OWN_FIELDS or field.hidden or field.read_only or field.permlevel:
		return False
	if field.fieldtype in no_value_fields or field.fieldtype in table_fields:
		return False
	return bool(field.reqd or field.allow_in_quick_entry)


@frappe.whitelist()
def extra_fields() -> list[dict]:
	"""The company's own Serial No fields the dialog shows, as `fieldname`, `label`, `fieldtype`, `options`, `reqd`."""
	frappe.has_permission(SERIAL_NO, "create", throw=True)
	return [
		{
			"fieldname": field.fieldname,
			"label": _(field.label),
			"fieldtype": field.fieldtype,
			"options": field.options,
			"reqd": int(bool(field.reqd)),
		}
		for field in frappe.get_meta(SERIAL_NO).fields
		if is_extra_field(field)
	]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def registrable_items(doctype, txt, searchfield, start, page_len, filters=None) -> list[tuple[str, str]]:
	"""The Item field's choices: `(Item, Item name)` for each Item that can be registered, by its name or Item name.
	The user's Item permissions (User Permissions and the like) apply.

	The text is found anywhere in the code or the name through the Item rule's index (ERPNext's Item Search Index,
	docs/search.md), and the Items it gives are read again with the text. A text the index does not answer (shorter than
	three characters, or before the index is built) finds no Item."""
	frappe.has_permission("Item", "read", throw=True)
	params, conditions = {}, []
	text = (txt or "").strip()
	if text:
		found = engine.index_names("Item", text, ["name", "item_name"])
		if not found:
			return []

		params.update(found=tuple(found), text=like_contains(text))
		conditions.append(
			"AND `tabItem`.name IN %(found)s AND (`tabItem`.name LIKE %(text)s OR `tabItem`.item_name LIKE %(text)s)"
		)
	query = REGISTRABLE_QUERY.format(
		fields=", ".join(f"`tabItem`.{fieldname}" for fieldname in rule.REGISTRABLE_FIELDS),
		has_terms=HAS_TERMS,
		conditions="\n\t".join(conditions),
		match_conditions=get_match_cond("Item"),
	)
	start, stop = int(start), int(start) + int(page_len)
	rows = _registrable_rows(query, params, max(stop, 1))
	return [(item.name, item.item_name) for item in islice(rows, start, stop)]


def _registrable_rows(query: str, params: dict, chunk: int):
	"""The registrable Items of `query`, read `chunk` rows at a time, only as far as the caller takes them."""
	offset = 0
	while True:
		rows = frappe.db.sql(query, {**params, "limit": chunk, "offset": offset}, as_dict=True)
		yield from (item for item in rows if rule.is_registrable(item))
		if len(rows) < chunk:
			return
		offset += chunk


@frappe.whitelist()
def item_of_serial(serial_no: str) -> str | None:
	"""The Item of the serial `serial_no` when it exists, else None (a serial new to ERPNext: the person picks the Item).
	It needs the permission `register_serial` needs to take the serial over, so it tells no more than that call."""
	frappe.has_permission(SERIAL_NO, "create", throw=True)
	serial_no = (serial_no or "").strip()
	if not serial_no or not frappe.db.exists(SERIAL_NO, serial_no):
		return None
	frappe.has_permission(SERIAL_NO, "write", serial_no, throw=True)
	return frappe.db.get_value(SERIAL_NO, serial_no, "item_code")


@frappe.whitelist()
def unit_notes(serial_no: str, bought_on: str | None = None) -> dict:
	"""What the dialog shows of a serial as soon as it is typed, before the Use: `facts`, the lines "Sold through" (the
	dealer) and "Shipped on" for a serial that exists and that the person may take over, and `warnings`, which says so when
	`bought_on` is before it shipped (a warning only: a caller's dates are rough). A new serial has neither."""
	frappe.has_permission(SERIAL_NO, "create", throw=True)
	sold_through, shipped_on = _sold_through(serial_no)
	facts = []
	if sold_through:
		facts.append({"label": _("Sold through"), "value": sold_through})
	if shipped_on:
		facts.append({"label": _("Shipped on"), "value": formatdate(shipped_on)})
	warning = _shipped_warning(bought_on, shipped_on) if bought_on else None
	return {"facts": facts, "warnings": [warning] if warning else []}


@frappe.whitelist()
def uses_of(item_code: str) -> list[str]:
	"""The uses the warranty terms of `item_code` name, in the order of its table. The dialog asks "Use" when there are
	two or more."""
	frappe.has_permission(SERIAL_NO, "create", throw=True)
	return terms.uses_of(item_code) if item_code else []


@frappe.whitelist()
def preview(item_code: str, bought_on: str, serial_no: str | None = None, use: str | None = None) -> dict:
	"""What the coverage of a unit of `item_code` bought on `bought_on`, for `use`, will say today:
	`covered` (whether it covers any component today), `line`, the coverage in one sentence, and `view`, what the dialog
	draws: a row for each component (`coverage.view`). A model that gives no coverage says "not covered"."""
	frappe.has_permission(SERIAL_NO, "create", throw=True)
	start = getdate(bought_on)
	ends = rule.ends_of(start, terms.terms_of(item_code, use or None))
	row = SimpleNamespace(name="", start_date=start, customer=None, components=ends)
	answer = rule.answer([row], getdate(nowdate()))
	return {
		"covered": answer.any_covered,
		"line": claims.coverage_line(answer),
		"view": coverage.view(answer),
	}


def _take_over_refusal(serial_no: str, unit, customer: str | None = None) -> str | None:
	"""Why `unit` cannot be taken over by `customer`, else None. The one rule of a take-over, used by `_take_over` and
	`can_take_over_many`: the unit is out of stock (no warehouse), and its owner is empty, a dealer, or `customer` itself.
	With no `customer`, any owner that is not a dealer refuses."""
	if unit.warehouse:
		return _("{0} is still in stock. Check the number.").format(serial_no)

	if unit.customer and unit.customer != customer and not is_dealer(unit.customer):
		return _("{0} is registered to {1}.").format(serial_no, unit.customer)

	return None


@frappe.whitelist()
def can_take_over_many(serial_nos: str | list[str]) -> list[str]:
	"""The serials of `serial_nos` that exist, that the person may change, and that a customer can take over
	(`_take_over_refusal`): out of stock, with no owner or a dealer as owner. The Pick window asks it once for the rows a
	search found, to show "Register" on each. A person who may not make a Serial No gets none, never an error."""
	if not frappe.has_permission(SERIAL_NO, "create"):
		return []

	wanted = [
		name.strip() for name in frappe.parse_json(serial_nos) or [] if isinstance(name, str) and name.strip()
	]
	if not wanted:
		return []

	units = frappe.get_all(
		SERIAL_NO,
		filters={"name": ["in", wanted]},
		fields=["name", "warehouse", "customer"],
		ignore_permissions=True,
	)

	return [
		unit.name
		for unit in units
		if frappe.has_permission(SERIAL_NO, "write", unit.name)
		and _take_over_refusal(unit.name, unit) is None
	]


def _sold_through(serial_no: str | None) -> tuple[str | None, date | None]:
	"""The dealer and the ship day of a serial that exists and that the person may take over, else (None, None). A unit
	a dealer owns (a delivery to it) is sold through that dealer too."""
	serial_no = (serial_no or "").strip()
	if not serial_no or not frappe.db.exists(SERIAL_NO, serial_no):
		return None, None
	if not frappe.has_permission(SERIAL_NO, "write", serial_no):
		return None, None
	unit = frappe.db.get_value(SERIAL_NO, serial_no, ["dealer", "shipped_on", "customer"], as_dict=True)
	dealer = unit.dealer or (unit.customer if is_dealer(unit.customer) else None)
	return dealer or None, unit.shipped_on or None


def _shipped_warning(bought_on: str, shipped_on: date | None) -> str | None:
	if not shipment.bought_before_shipped(getdate(bought_on), shipped_on):
		return None
	return _("Bought on is before the day this unit shipped, {0}. Check the date.").format(
		formatdate(shipped_on)
	)


@frappe.whitelist()
def register_serial(
	customer: str,
	serial_no: str,
	item_code: str,
	bought_on: str,
	extra: str | dict | None = None,
	proof_of_purchase: str | None = None,
	use: str | None = None,
) -> dict:
	"""Makes the Serial No (or takes the ownerless one that exists) for the customer, and the coverage the Item gives from
	`bought_on`, for `use`. `use` is needed when the Item's terms name two uses or more, and must be one of them.
	`extra` holds the values of the company's own fields (`extra_fields`); a name that is not one of them is
	refused. `proof_of_purchase` is the URL of a private file the person uploaded: it becomes an attachment of the
	coverage, or of the Serial No when the model gives none. Returns `serial_no`, `coverage` (the Warranty Coverage's name, None when the model gives none) and `line`."""
	frappe.has_permission(SERIAL_NO, "create", throw=True)
	frappe.has_permission(WARRANTY_COVERAGE, "create", throw=True)
	serial_no = (serial_no or "").strip()
	if not serial_no:
		frappe.throw(_("Name the serial."))
	if not frappe.db.exists("Customer", customer):
		frappe.throw(_("Customer {0} does not exist.").format(customer), frappe.DoesNotExistError)
	if getdate(bought_on) > getdate(nowdate()):
		frappe.throw(_("Bought on cannot be a day to come."))
	values = _own_values(extra)
	proof = _proof_file(proof_of_purchase)
	use = _check_use(item_code, use or None)
	if frappe.db.exists(SERIAL_NO, serial_no):
		_take_over(serial_no, customer, item_code, values)
	else:
		_check_registrable(item_code)
		_make(serial_no, customer, item_code, values)
	made = None
	if terms.terms_of(item_code, use):
		made = coverage.register(
			coverage_item=item_code,
			serial_no=serial_no,
			customer=customer,
			start_date=getdate(bought_on),
			source_doctype=SERIAL_NO,
			source_name=serial_no,
			use=use,
		)
	if proof:
		_attach_proof(proof, (WARRANTY_COVERAGE, made) if made else (SERIAL_NO, serial_no))
	return {
		"serial_no": serial_no,
		"coverage": made,
		"line": claims.coverage_line(coverage.resolve(serial_no)),
	}


def _own_values(extra: str | dict | None) -> dict:
	given = frappe.parse_json(extra) if extra else {}
	allowed = {field.fieldname for field in frappe.get_meta(SERIAL_NO).fields if is_extra_field(field)}
	unknown = sorted(set(given) - allowed)
	if unknown:
		frappe.throw(_("{0} is not a field of the Register dialog.").format(", ".join(unknown)))
	return dict(given)


def _check_use(item_code: str, use: str | None) -> str | None:
	"""The use the coverage is made for. An Item whose terms name two uses or more needs one of them; with one, it is
	that one. A use the terms do not name is refused when they name any."""
	uses = terms.uses_of(item_code)
	if use and uses and use not in uses:
		frappe.throw(_("{0} has no terms for the use {1}.").format(item_code, use))
	if not use and len(uses) > 1:
		frappe.throw(_("Pick the Use: {0} has terms for {1}.").format(item_code, ", ".join(uses)))
	return use or next(iter(uses), None)


def _check_registrable(item_code: str) -> None:
	item = frappe.get_cached_value("Item", item_code, rule.REGISTRABLE_FIELDS, as_dict=True)
	if item:
		item = {**item, "has_warranty_terms": bool(terms.terms_of(item_code))}
	if not item or not rule.is_registrable(item):
		frappe.throw(
			_(
				"{0} cannot be registered: only an enabled Item, not a template or plan, with a warranty or serials can."
			).format(item_code)
		)


def _proof_file(file_url: str | None) -> str | None:
	"""The name of the File record for `file_url`, which must be a private file of the person's own: a receipt holds a
	name and an address, so a public file is refused."""
	file_url = (file_url or "").strip()
	if not file_url:
		return None
	name = frappe.db.get_value(
		"File",
		{
			"file_url": file_url,
			"is_private": 1,
			"attached_to_doctype": ("is", "not set"),
			"owner": frappe.session.user,
		},
	)
	if not name:
		frappe.throw(_("The proof of purchase must be a private file that was just uploaded."))
	frappe.get_doc("File", name).check_permission("write")
	return name


def _attach_proof(file_name: str, document: tuple[str, str]) -> None:
	doctype, name = document
	values = {"attached_to_doctype": doctype, "attached_to_name": name}
	if frappe.db.exists("File Document Type", PROOF_OF_PURCHASE):
		values["document_type"] = PROOF_OF_PURCHASE
	frappe.db.set_value("File", file_name, values)


def _make(serial_no: str, customer: str, item_code: str, values: dict) -> None:
	"""The unit is the customer's from the start, so it is theirs even when its model gives no coverage to stamp it."""
	frappe.get_doc(
		{
			"doctype": SERIAL_NO,
			"serial_no": serial_no,
			"item_code": item_code,
			"company": _company(),
			"customer": customer,
			**values,
		}
	).insert()


def _take_over(serial_no: str, customer: str, item_code: str, values: dict) -> None:
	unit = frappe.get_doc(SERIAL_NO, serial_no)
	unit.check_permission("write")
	if unit.item_code != item_code:
		frappe.throw(_("{0} is a {1}, not a {2}.").format(serial_no, unit.item_code, item_code))

	refusal = _take_over_refusal(serial_no, unit, customer)
	if refusal:
		frappe.throw(refusal)

	if unit.customer == customer and frappe.db.exists(
		WARRANTY_COVERAGE, {"serial_no": serial_no, "customer": customer, "docstatus": 1}
	):
		frappe.throw(_("{0} is registered to {1} already.").format(serial_no, customer))

	# A dealer's unit is the end customer's to register. The dealer stays on the unit as "Sold Through".
	if unit.customer and unit.customer != customer and not unit.dealer:
		unit.dealer = unit.customer

	unit.update({"customer": customer, **values})
	unit.save()


def _company() -> str:
	company = frappe.defaults.get_user_default("Company") or frappe.defaults.get_global_default("company")  # pyright: ignore[reportAttributeAccessIssue]  frappe loads this submodule at start
	if not company:
		frappe.throw(_("Set a default Company before registering a serial."))
	return company


def _iso(day) -> str | None:
	return day.isoformat() if day else None
