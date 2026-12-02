# License: MIT

import re
import sqlite3
from datetime import date
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.search import engine
from hub_erp.search.__tests__.fake_site import FakeSite, like
from hub_erp.service import registration as module
from hub_erp.service import rule

# The framework's own lists of the field types that hold no value.
LAYOUT = ("Section Break", "Column Break", "Tab Break", "HTML", "Button", "Heading")
TABLES = ("Table", "Table MultiSelect")


@pytest.fixture(autouse=True)
def frappe_types():
	with (
		mock.patch.object(module, "no_value_fields", LAYOUT),
		mock.patch.object(module, "table_fields", TABLES),
	):
		yield


def field(**values):
	return SimpleNamespace(
		**{
			"fieldname": "dealer",
			"fieldtype": "Data",
			"hidden": 0,
			"read_only": 0,
			"permlevel": 0,
			"reqd": 0,
			"allow_in_quick_entry": 0,
			**values,
		}
	)


def test_a_mandatory_field_a_company_added_is_in_the_dialog():
	assert module.is_extra_field(field(reqd=1))


def test_a_field_marked_allow_in_quick_entry_is_in_the_dialog():
	assert module.is_extra_field(field(allow_in_quick_entry=1))


def test_a_field_that_is_neither_is_not():
	assert not module.is_extra_field(field())


@pytest.mark.parametrize("fieldname", ["serial_no", "item_code", "customer", "company"])
def test_what_the_dialog_asks_for_itself_is_not_listed_again(fieldname):
	assert not module.is_extra_field(field(fieldname=fieldname, reqd=1))


@pytest.mark.parametrize(
	"changed",
	[
		{"hidden": 1},
		{"read_only": 1},
		{"permlevel": 1},
		{"fieldtype": "Section Break"},
		{"fieldtype": "Table"},
	],
)
def test_a_field_a_person_cannot_type_is_not_in_the_dialog(changed):
	assert not module.is_extra_field(field(reqd=1, **changed))


def test_a_serial_still_in_stock_is_not_taken_over():
	unit = mock.Mock(item_code="SR-TREADMILL", warehouse="Stores - SC", customer=None)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.get_doc.return_value = unit
		frappe.throw.side_effect = RuntimeError
		with pytest.raises(RuntimeError):
			module._take_over("SR-STOCK-1", "Jane Alvarez", "SR-TREADMILL", {})
		frappe.throw.assert_called_once_with("SR-STOCK-1 is still in stock. Check the number.")
	unit.save.assert_not_called()


class Row(dict):
	"""A database row: read by key or by name, like the framework's."""

	__getattr__ = dict.__getitem__


def test_the_item_list_has_the_registrable_items_a_page_at_a_time():
	rows = [
		Row(name="T85", item_name="Treadmill", has_serial_no=1),
		Row(name="F63", item_name="Treadmill F63", warranty_period="365"),
		Row(name="PART", item_name="A belt", warranty_period="1 year"),
		Row(name="E35", item_name="Elliptical", has_warranty_terms=1),
	]
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_match_cond", return_value=""),
	):
		frappe.db.sql.side_effect = lambda query, params, as_dict: rows[
			params["offset"] : params["offset"] + params["limit"]
		]
		first = module.registrable_items("Item", "", "name", 0, 2)
		second = module.registrable_items("Item", "", "name", 2, 2)
	assert first == [("T85", "Treadmill"), ("F63", "Treadmill F63")]
	assert second == [("E35", "Elliptical")]


def test_the_first_page_reads_no_more_of_a_large_catalog_than_it_shows():
	rows = [Row(name=f"T{index:04}", item_name="Treadmill", has_serial_no=1) for index in range(5000)]
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_match_cond", return_value=""),
	):
		frappe.db.sql.side_effect = lambda query, params, as_dict: rows[
			params["offset"] : params["offset"] + params["limit"]
		]
		page = module.registrable_items("Item", "", "name", 0, 20)
	assert page == [(row.name, "Treadmill") for row in rows[:20]]
	frappe.db.sql.assert_called_once()
	assert frappe.db.sql.call_args.args[1]["limit"] == 20


ITEM_INDEX = "erpnext.stock.doctype.item.item_search.get_item_search_candidates"
# One column each, and `name` once.
ITEM_COLUMNS = tuple(dict.fromkeys(("name", "item_name", *rule.REGISTRABLE_FIELDS)))


def registrable_names(txt, *, built=True):
	"""The Items `registrable_items` lists for `txt` on a site of four Items that each track serials, its query run as
	MariaDB would run it: the Items in the ERP's Item Search Index, or in the table when `built` is False."""
	site = FakeSite()
	site.add("Item", "BELT-T85", item_name="Drive belt", has_serial_no=1)
	site.add("Item", "T85", item_name="T85 Treadmill", has_serial_no=1)
	site.add("Item", "HEX-50%", item_name="Hex bolt", has_serial_no=1)
	site.add("Item", "HEX-500", item_name="Hex bolt", has_serial_no=1)
	site.item_search_index(ITEM_INDEX, built=built)
	db = sqlite3.connect(":memory:")
	db.row_factory = sqlite3.Row
	# MariaDB's LIKE: `%` and `_` are wildcards, a backslash makes the next character plain, case is ignored.
	db.create_function("like", 2, lambda pattern, value: like(value, pattern))
	columns = ", ".join(f"`{column}`" for column in ITEM_COLUMNS)
	db.execute(f"CREATE TABLE `tabItem` ({columns})")
	db.execute("CREATE TABLE `tabItem Warranty Term` (parent, parenttype, parentfield, lifetime, days)")
	db.executemany(
		f"INSERT INTO `tabItem` ({columns}) VALUES ({', '.join('?' for _ in ITEM_COLUMNS)})",
		[[item.get(column, 0) for column in ITEM_COLUMNS] for item in site.tables["Item"]],
	)

	def sql(query, params, as_dict):
		names = {}
		for key, value in params.items():
			if isinstance(value, tuple):
				names.update({f"{key}{n}": item for n, item in enumerate(value)})
				query = query.replace(
					f"%({key})s", "(" + ", ".join(f":{key}{n}" for n in range(len(value))) + ")"
				)
		query = re.sub(r"%\((\w+)\)s", r":\1", query)
		return [Row(row) for row in db.execute(query, {**params, **names})]

	with (
		site.serving(engine),
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_match_cond", return_value=""),
	):
		frappe.db.sql.side_effect = sql
		return [name for name, _item_name in module.registrable_items("Item", txt, "name", 0, 20)]


def test_the_item_list_finds_the_code_or_the_name_anywhere_through_the_item_index():
	assert registrable_names("t85") == ["BELT-T85", "T85"]
	assert registrable_names("readm") == ["T85"]


def test_a_percent_sign_in_the_item_search_is_matched_as_typed():
	assert registrable_names("HEX-50%") == ["HEX-50%"]


@pytest.mark.parametrize("built", [True, False])
def test_an_item_search_shorter_than_three_characters_finds_no_item(built):
	assert registrable_names("T8", built=built) == []


def test_the_item_list_finds_the_items_in_the_table_when_the_item_index_cannot_answer():
	assert registrable_names("t85", built=False) == ["BELT-T85", "T85"]
	assert registrable_names("readm", built=False) == ["T85"]
	assert registrable_names("HEX-50%", built=False) == ["HEX-50%"]


def test_a_new_serial_of_an_item_that_gives_no_warranty_is_refused():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.get_cached_value.return_value = {"warranty_period": "1 year"}
		frappe.throw.side_effect = RuntimeError
		with pytest.raises(RuntimeError):
			module._check_registrable("PART")


def test_a_new_serial_of_a_registrable_item_is_accepted():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.get_cached_value.return_value = {"has_serial_no": 1}
		module._check_registrable("T85")
		frappe.throw.assert_not_called()


def test_a_serial_bought_on_a_day_to_come_is_refused():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "nowdate", return_value="2026-10-28"),
		mock.patch.object(module, "getdate", side_effect=date.fromisoformat),
	):
		frappe.throw.side_effect = RuntimeError
		with pytest.raises(RuntimeError):
			module.register_serial("Jane Alvarez", "SR-1", "T85", "2026-10-29")
		frappe.throw.assert_called_once_with("Bought on cannot be a day to come.")
		frappe.get_doc.assert_not_called()


def taken_over(unit, dealers=("Fitness Outlet",)):
	"""`_take_over` of a serial by Jane Alvarez, on a site whose dealers are `dealers`."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "is_dealer", side_effect=lambda customer: customer in dealers),
	):
		frappe.get_doc.return_value = unit
		frappe.throw.side_effect = RuntimeError
		module._take_over("SR-1", "Jane Alvarez", "T85", {})
	return unit


def a_unit(**values):
	return mock.Mock(**{"item_code": "T85", "warehouse": None, "customer": None, "dealer": None, **values})


def test_a_unit_a_dealer_owns_is_taken_over_and_the_dealer_moves_to_sold_through():
	unit = taken_over(a_unit(customer="Fitness Outlet"))
	assert unit.dealer == "Fitness Outlet"
	unit.update.assert_called_once_with({"customer": "Jane Alvarez"})
	unit.save.assert_called_once_with()


def test_the_dealer_a_unit_was_sold_through_stays_when_a_dealer_owned_unit_is_taken_over():
	unit = taken_over(a_unit(customer="Fitness Outlet", dealer="First Dealer"))
	assert unit.dealer == "First Dealer"
	unit.save.assert_called_once_with()


def test_a_unit_with_no_owner_is_taken_over_and_keeps_its_dealer():
	unit = taken_over(a_unit(dealer="First Dealer"))
	assert unit.dealer == "First Dealer"
	unit.update.assert_called_once_with({"customer": "Jane Alvarez"})


def test_a_unit_another_customer_owns_is_not_taken_over():
	unit = a_unit(customer="Ken Wu")
	with pytest.raises(RuntimeError):
		taken_over(unit)
	unit.save.assert_not_called()


def test_the_sold_through_dealer_and_ship_day_of_a_unit_are_read_for_the_person_who_may_take_it_over():
	unit = Row(dealer="Fitness Outlet", shipped_on=date(2026, 3, 2), customer=None)
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "is_dealer", return_value=False),
	):
		frappe.db.get_value.return_value = unit
		assert module._sold_through(" SR-1 ") == ("Fitness Outlet", date(2026, 3, 2))
		frappe.db.exists.assert_called_once_with("Serial No", "SR-1")


def test_a_unit_a_dealer_owns_is_sold_through_that_dealer():
	unit = Row(dealer=None, shipped_on=None, customer="Fitness Outlet")
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "is_dealer", return_value=True),
	):
		frappe.db.get_value.return_value = unit
		assert module._sold_through("SR-1") == ("Fitness Outlet", None)


def test_a_unit_a_customer_owns_is_sold_through_no_one():
	unit = Row(dealer=None, shipped_on=None, customer="Ken Wu")
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "is_dealer", return_value=False),
	):
		frappe.db.get_value.return_value = unit
		assert module._sold_through("SR-1") == (None, None)


def test_a_serial_that_does_not_exist_says_nothing_about_its_dealer():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.return_value = False
		assert module._sold_through("SR-NEW") == (None, None)
		assert module._sold_through("") == (None, None)


def test_a_serial_the_person_may_not_take_over_says_nothing_about_its_dealer():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.has_permission.return_value = False
		assert module._sold_through("SR-1") == (None, None)
		frappe.db.get_value.assert_not_called()


def test_a_day_bought_before_the_ship_day_warns_with_the_ship_day():
	with (
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "getdate", side_effect=date.fromisoformat),
		mock.patch.object(module, "formatdate", side_effect=lambda day: day.strftime("%m-%d-%Y")),
	):
		assert (
			module._shipped_warning("2026-03-01", date(2026, 3, 2))
			== "Bought on is before the day this unit shipped, 03-02-2026. Check the date."
		)
		assert module._shipped_warning("2026-03-02", date(2026, 3, 2)) is None
		assert module._shipped_warning("2026-03-01", None) is None


def test_a_proof_of_purchase_that_is_not_a_private_upload_is_refused():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
	):
		frappe.db.get_value.return_value = None
		frappe.session.user = "rep@example.com"
		frappe.throw.side_effect = RuntimeError
		with pytest.raises(RuntimeError):
			module._proof_file("/files/receipt.pdf")
		filters = frappe.db.get_value.call_args.args[1]
		assert filters["is_private"] == 1
		assert filters["file_url"] == "/files/receipt.pdf"
		assert filters["owner"] == "rep@example.com"


def test_no_proof_of_purchase_is_no_file():
	assert module._proof_file(None) is None
	assert module._proof_file("  ") is None


def test_the_proof_of_purchase_is_pointed_at_the_document_with_its_kind():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.return_value = True
		module._attach_proof("abc123", ("Warranty Coverage", "WC-0001"))
	frappe.db.set_value.assert_called_once_with(
		"File",
		"abc123",
		{
			"attached_to_doctype": "Warranty Coverage",
			"attached_to_name": "WC-0001",
			"document_type": "Proof of purchase",
		},
	)


def test_the_proof_of_purchase_is_still_attached_when_staff_removed_its_kind():
	with mock.patch.object(module, "frappe") as frappe:
		frappe.db.exists.return_value = None
		module._attach_proof("abc123", ("Serial No", "SR-1"))
	frappe.db.exists.assert_called_once_with("File Document Type", "Proof of purchase")
	frappe.db.set_value.assert_called_once_with(
		"File", "abc123", {"attached_to_doctype": "Serial No", "attached_to_name": "SR-1"}
	)


@pytest.mark.parametrize(
	"coverage_name, document",
	[("WC-0001", ("Warranty Coverage", "WC-0001")), (None, ("Serial No", "SR-1"))],
)
def test_the_proof_goes_on_the_coverage_or_else_on_the_serial(coverage_name, document):
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "terms") as terms,
		mock.patch.object(module, "coverage") as coverage,
		mock.patch.object(module, "claims"),
		mock.patch.object(module, "_make"),
		mock.patch.object(module, "_own_values", return_value={}),
		mock.patch.object(module, "_check_use", return_value=None),
		mock.patch.object(module, "_proof_file", return_value="abc123"),
		mock.patch.object(module, "_attach_proof") as attach,
		mock.patch.object(module, "nowdate", return_value="2026-10-28"),
		mock.patch.object(module, "getdate", side_effect=date.fromisoformat),
	):
		frappe.db.exists.side_effect = lambda doctype, name=None: doctype == "Customer"
		terms.terms_of.return_value = coverage_name is not None
		coverage.register.return_value = coverage_name
		module.register_serial("Jane", "SR-1", "T85", "2026-05-01", proof_of_purchase="/private/files/r.pdf")
	attach.assert_called_once_with("abc123", document)


@pytest.fixture
def uses():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module.terms, "uses_of", return_value=["Residential", "Commercial"]) as uses_of,
	):
		frappe.throw.side_effect = RuntimeError
		yield mock.Mock(frappe=frappe, uses_of=uses_of)


def test_a_model_with_home_and_business_terms_needs_the_use(uses):
	with pytest.raises(RuntimeError):
		module._check_use("T85", None)
	uses.frappe.throw.assert_called_once_with("Pick the Use: T85 has terms for Residential, Commercial.")


def test_a_use_the_model_has_no_terms_for_is_refused(uses):
	with pytest.raises(RuntimeError):
		module._check_use("T85", "Rental")


def test_the_use_picked_is_kept(uses):
	assert module._check_use("T85", "Commercial") == "Commercial"


def test_a_model_with_one_use_takes_it_without_asking(uses):
	uses.uses_of.return_value = ["Residential"]
	assert module._check_use("T85", None) == "Residential"


def test_a_model_whose_terms_name_no_use_has_none(uses):
	uses.uses_of.return_value = []
	assert module._check_use("F63", None) is None


def unit_notes_for(sold_through, shipped_on, bought_on=None):
	with (
		mock.patch.object(module, "frappe"),
		mock.patch.object(module, "_", side_effect=lambda text: text),
		mock.patch.object(module, "_sold_through", return_value=(sold_through, shipped_on)),
		mock.patch.object(module, "getdate", side_effect=date.fromisoformat),
		mock.patch.object(module, "formatdate", side_effect=lambda day: day.strftime("%m-%d-%Y")),
	):
		return module.unit_notes("SR-1", bought_on)


def test_the_unit_notes_say_who_sold_the_serial_and_when_it_shipped():
	assert unit_notes_for("Fitness Outlet", date(2026, 3, 2)) == {
		"facts": [
			{"label": "Sold through", "value": "Fitness Outlet"},
			{"label": "Shipped on", "value": "03-02-2026"},
		],
		"warnings": [],
	}


def test_the_unit_notes_of_a_serial_with_no_dealer_or_ship_day_are_empty():
	assert unit_notes_for(None, None, "2026-03-01") == {"facts": [], "warnings": []}


def test_the_unit_notes_warn_when_the_day_bought_is_before_the_ship_day():
	notes = unit_notes_for("Fitness Outlet", date(2026, 3, 2), "2026-03-01")
	assert notes["warnings"] == ["Bought on is before the day this unit shipped, 03-02-2026. Check the date."]
	assert unit_notes_for("Fitness Outlet", date(2026, 3, 2), "2026-03-02")["warnings"] == []


def takeable(units, *, dealers=("Fitness Outlet",), may_create=True, may_write=True):
	"""`can_take_over_many` of the names of `units` on a site whose dealers are `dealers`. `units` are the rows the
	database holds; a name asked that is not among them does not exist."""
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "is_dealer", side_effect=lambda customer: customer in dealers),
	):
		frappe.parse_json.side_effect = lambda value: value
		frappe.has_permission.side_effect = lambda doctype, ptype, *_args: (
			may_create if ptype == "create" else may_write
		)
		frappe.get_all.side_effect = lambda _doctype, filters, **_kwargs: [
			unit for unit in units if unit.name in filters["name"][1]
		]
		return module.can_take_over_many([unit.name for unit in units] + ["  ", "SR-NEW"])


# The documented rule (`registration.py` docstring): a unit with a warehouse is refused; one with no owner or a dealer owner is
# taken over; one another customer owns is refused.
def test_the_units_that_can_be_taken_over_are_out_of_stock_with_no_owner_or_a_dealer_owner():
	units = [
		Row(name="SR-1", warehouse=None, customer=None),
		Row(name="SR-2", warehouse=None, customer="Fitness Outlet"),
		Row(name="SR-3", warehouse=None, customer="Ken Wu"),
		Row(name="SR-4", warehouse="Stores - SC", customer=None),
		Row(name="SR-5", warehouse="Stores - SC", customer="Fitness Outlet"),
	]

	assert takeable(units) == ["SR-1", "SR-2"]


def test_a_unit_the_person_may_not_change_cannot_be_taken_over():
	assert takeable([Row(name="SR-1", warehouse=None, customer=None)], may_write=False) == []


def test_a_person_who_may_not_make_a_serial_gets_none_and_no_error():
	assert takeable([Row(name="SR-1", warehouse=None, customer=None)], may_create=False) == []
