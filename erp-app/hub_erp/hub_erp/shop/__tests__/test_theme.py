# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.shop import theme as module


class Site:
	def __init__(self, website_theme=None):
		self.records = {}
		self.settings = SimpleNamespace(website_theme=website_theme, save=mock.Mock())
		self.saved = []

	def exists(self, doctype, name):
		return (doctype, name) in self.records

	def get_single_value(self, doctype, field):
		return self.settings.website_theme

	def get_doc(self, doctype, name=None):
		if isinstance(doctype, dict):
			values = dict(doctype)
			theme = SimpleNamespace(
				**values,
				get=lambda field: getattr(theme, field, None),
				update=lambda new: theme.__dict__.update(new),
				insert=lambda: self.records.__setitem__(
					(values["doctype"], values.get("name") or values["theme"]), theme
				),
				save=lambda: self.saved.append(theme),
			)
			return theme
		return self.records[(doctype, name)]


@pytest.fixture
def make_site():
	def make(website_theme=None):
		state = Site(website_theme)
		patcher = mock.patch.object(module, "frappe")
		frappe = patcher.start()
		frappe.db.exists.side_effect = state.exists
		frappe.db.get_single_value.side_effect = state.get_single_value
		frappe.get_doc.side_effect = state.get_doc
		frappe.get_single.return_value = state.settings
		state.patcher = patcher
		return state

	states = []

	def factory(website_theme=None):
		state = make(website_theme)
		states.append(state)
		return state

	yield factory
	for state in states:
		state.patcher.stop()


def test_the_theme_holds_the_scss_of_the_two_files(make_site):
	site = make_site()

	module.apply_shop_theme()

	theme = site.records[("Website Theme", "Hub Shop")]
	assert theme.custom_overrides == (module.THEME_DIR / "overrides.scss").read_text(encoding="utf-8")
	assert theme.custom_scss == (module.THEME_DIR / "custom.scss").read_text(encoding="utf-8")


def test_the_four_colour_records_are_made_once_with_their_values(make_site):
	site = make_site()

	module.apply_shop_theme()

	assert {name: site.records[("Color", name)].color for name in module.COLORS} == {
		"Shop Black": "#000000",
		"Shop Ink": "#1d1d1f",
		"Shop Grey": "#f5f5f7",
		"Shop White": "#ffffff",
	}


@pytest.mark.parametrize("current", [None, "", "Standard"])
def test_the_site_switches_to_the_theme_when_it_has_none_or_the_standard_one(make_site, current):
	site = make_site(current)

	module.apply_shop_theme()

	assert site.settings.website_theme == "Hub Shop"


def test_a_theme_staff_chose_stays(make_site):
	site = make_site("Acme Dark")

	module.apply_shop_theme()

	assert site.settings.website_theme == "Acme Dark"
	site.settings.save.assert_not_called()


def test_a_second_run_saves_nothing(make_site):
	site = make_site()
	module.apply_shop_theme()
	site.settings.save.reset_mock()

	assert module.apply_shop_theme() == []
	assert site.saved == []
	site.settings.save.assert_not_called()


def test_a_changed_file_is_written_into_the_record_and_a_colour_staff_changed_stays(make_site):
	site = make_site()
	module.apply_shop_theme()
	site.records[("Color", "Shop Black")].color = "#111111"
	theme = site.records[("Website Theme", "Hub Shop")]
	theme.custom_scss = "/* an older file */"
	theme.primary_color = "Acme Red"

	module.apply_shop_theme()

	assert theme.custom_scss == (module.THEME_DIR / "custom.scss").read_text(encoding="utf-8")
	assert theme.primary_color == "Acme Red"
	assert site.records[("Color", "Shop Black")].color == "#111111"
	assert site.saved == [theme]
