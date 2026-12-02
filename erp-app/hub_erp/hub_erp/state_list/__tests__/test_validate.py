# License: MIT
"""The seams are the save hook `check_states`, called the way the framework calls it on a document, and the whitelisted `states`. The
database is a stand-in with the real ISO 3166-2 rows Hub Core ships (`data/iso_3166_2.json`) and the framework's own Country codes
(`us`, `ca`, `de`). Expected values are ISO's: `US-TX` Texas, `CA-ON` Ontario, `DE-BY` Bayern. The list of state boxes is
hub_erp's own `hub_erp_state_fields` (hooks.py), as the framework's `get_hooks` gathers it: each field's value in a list."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp import hooks
from hub_erp.state_list import api, fields, load, lookup
from hub_erp.state_list import validate as module

ROWS = [tuple(row) for row in json.loads(Path(load.DATA).read_text(encoding="utf-8"))["subdivisions"]]
COUNTRY_CODES = {"United States": "us", "Canada": "ca", "Germany": "de", "Made-up Land": None}
GATHERED = {
	doctype: {field: [country] for field, country in rows.items()}
	for doctype, rows in hooks.hub_erp_state_fields.items()
}


class Refused(Exception):
	pass


class Record:
	"""A document as the hook reads it: fields, a meta that knows labels, and the saved copy the framework keeps on it."""

	def __init__(self, doctype, saved=None, **values):
		self.doctype = doctype
		self.saved = saved
		self.meta = SimpleNamespace(
			get_label=lambda fieldname: {"state": "State/Province"}.get(fieldname, fieldname)
		)
		self.__dict__.update(values)

	def get(self, fieldname):
		return self.__dict__.get(fieldname)

	def set(self, fieldname, value):
		setattr(self, fieldname, value)

	def has_value_changed(self, fieldname):
		return self.saved is None or self.saved.get(fieldname) != self.get(fieldname)


def address(state, country="United States", saved=None):
	return Record("Address", saved=saved, state=state, country=country)


@pytest.fixture
def site():
	"""A site in the United States, with the framework's Country list and the ISO rows."""
	with (
		mock.patch.object(module, "frappe") as validate_frappe,
		mock.patch.object(lookup, "frappe") as lookup_frappe,
		mock.patch.object(api, "frappe"),
		mock.patch.object(fields, "frappe") as fields_frappe,
	):
		fields_frappe.get_hooks.return_value = GATHERED
		validate_frappe.throw.side_effect = lambda message, *_: (_ for _ in ()).throw(Refused(message))
		validate_frappe.bold = lambda text: text
		validate_frappe.db.get_single_value.return_value = "United States"
		lookup_frappe.db.get_value.side_effect = lambda doctype, name, field, cache=False: COUNTRY_CODES.get(
			name
		)
		lookup_frappe.get_all.side_effect = lambda doctype, filters, fields, as_list: [
			row for row in ROWS if row[0].startswith(filters["common_code"][1].rstrip("%"))
		]
		yield SimpleNamespace(validate=validate_frappe, lookup=lookup_frappe, hooks=fields_frappe)


@pytest.mark.parametrize("typed", ["TX", "tx", "Texas", "US-TX", " texas "])
def test_a_save_stores_texas_as_tx(site, typed):
	doc = address(typed)

	module.check_states(doc)

	assert doc.state == "TX"


def test_a_canadian_province_is_stored_by_its_code(site):
	doc = address("Ontario", country="Canada")

	module.check_states(doc)

	assert doc.state == "ON"


def test_a_state_the_country_does_not_have_is_refused_and_the_message_names_the_field(site):
	with pytest.raises(Refused) as refused:
		module.check_states(address("Bayern"))

	assert "State/Province" in str(refused.value)
	assert "Bayern" in str(refused.value)


def test_the_same_name_is_fine_in_the_country_that_has_it(site):
	doc = address("Bayern", country="Germany")

	module.check_states(doc)

	assert doc.state == "BY"


def test_a_blank_state_is_fine(site):
	doc = address("")

	module.check_states(doc)

	assert doc.state == ""


def test_a_state_with_no_country_is_refused(site):
	with pytest.raises(Refused):
		module.check_states(address("TX", country=None))


def test_a_country_with_no_iso_code_keeps_the_state_as_typed(site):
	doc = address("Anywhere", country="Made-up Land")

	module.check_states(doc)

	assert doc.state == "Anywhere"


def test_a_record_saved_before_with_a_free_text_state_still_saves_when_the_state_did_not_change(site):
	old = address("Tx.")
	doc = address("Tx.", saved=old)

	module.check_states(doc)

	assert doc.state == "Tx."


def test_a_changed_country_makes_the_old_state_checked_again(site):
	old = address("TX", country="United States")
	doc = address("TX", country="Canada", saved=old)

	with pytest.raises(Refused):
		module.check_states(doc)


def test_a_tax_rule_checks_its_billing_and_its_shipping_state_against_their_own_countries(site):
	rule = Record(
		"Tax Rule",
		billing_state="Texas",
		billing_country="United States",
		shipping_state="Ontario",
		shipping_country="Canada",
	)

	module.check_states(rule)

	assert (rule.billing_state, rule.shipping_state) == ("TX", "ON")


def test_a_warehouse_has_no_country_and_takes_the_sites(site):
	warehouse = Record("Warehouse", state="Texas")

	module.check_states(warehouse)

	assert warehouse.state == "TX"


def test_contact_us_settings_keeps_its_state_to_the_list_of_its_country(site):
	settings = Record("Contact Us Settings", state="Ontario", country="Canada")

	module.check_states(settings)

	assert settings.state == "ON"


def test_a_row_another_app_adds_is_checked_too(site):
	site.hooks.get_hooks.return_value = {**GATHERED, "Delivery Stop": {"state": ["country"]}}
	stop = Record("Delivery Stop", state="Bayern", country="United States")

	with pytest.raises(Refused):
		module.check_states(stop)


def test_a_doctype_off_the_list_is_left_alone(site):
	doc = Record("Token Cache", state="any OAuth state")

	module.check_states(doc)

	assert doc.state == "any OAuth state"


def test_the_list_for_a_country_gives_names_to_show_and_codes_to_store(site):
	found = api.states("United States")

	assert {"value": "TX", "label": "Texas"} in found
	assert found == sorted(found, key=lambda entry: entry["label"].casefold())
	assert all(entry["value"] != "US-TX" for entry in found)


def test_a_country_with_no_code_has_an_empty_list(site):
	assert api.states("Made-up Land") == []
