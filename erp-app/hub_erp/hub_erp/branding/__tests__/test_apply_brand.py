# License: MIT

from unittest import mock

import pytest

from hub_erp.branding import apply_brand
from hub_erp.branding.types.brand import Brand

URL = "/files/acme-logo.png"
WITH_CRM = ["frappe", "erpnext", "hub_erp", "crm"]


@pytest.fixture
def brand(tmp_path):
	logo = tmp_path / "logo"
	logo.write_bytes(b"png bytes")
	return Brand("Acme", "acme-logo.png", str(logo))


def test_the_name_logo_and_footers_go_to_every_place_frappe_shows_its_own():
	assert apply_brand.wanted_settings("Acme", URL, with_crm=True) == {
		"System Settings": {"app_name": "Acme", "disable_standard_email_footer": 1},
		"Website Settings": {
			"app_name": "Acme",
			"app_logo": URL,
			"splash_image": URL,
			"banner_image": URL,
			"favicon": URL,
			"footer_powered": "© Acme",
		},
		"Navbar Settings": {"app_logo": URL},
		"FCRM Settings": {"brand_name": "Acme", "brand_logo": URL, "favicon": URL},
	}


def test_the_theme_s_scales_go_to_website_settings_next_to_the_name_and_logo():
	settings = apply_brand.wanted_settings("Acme", URL, with_crm=False, accent="iris", gray="slate")
	assert settings["Website Settings"]["hub_accent"] == "iris"
	assert settings["Website Settings"]["hub_gray"] == "slate"


def test_with_no_theme_in_brand_env_a_theme_set_by_hand_is_left_alone():
	settings = apply_brand.wanted_settings("Acme", URL, with_crm=False)
	assert "hub_accent" not in settings["Website Settings"]
	assert "hub_gray" not in settings["Website Settings"]


def test_without_crm_its_settings_are_left_out():
	assert "FCRM Settings" not in apply_brand.wanted_settings("Acme", URL, with_crm=False)


def _doc_with(values):
	doc = mock.MagicMock()
	doc.get.side_effect = values.get
	return doc


@pytest.fixture
def site():
	"""A site with CRM installed. A test sets the Single documents it reads."""
	with mock.patch.object(apply_brand, "frappe") as frappe:
		frappe.get_installed_apps.return_value = WITH_CRM
		yield frappe


@pytest.fixture
def logo_file():
	"""The logo's File, already on the site at URL."""
	with mock.patch.object(apply_brand, "ensure_logo_file", return_value=URL) as ensure:
		yield ensure


def test_a_document_that_already_has_the_values_is_not_saved(site, logo_file, brand):
	docs = {
		doctype: _doc_with(values)
		for doctype, values in apply_brand.wanted_settings(brand.name, URL, with_crm=True).items()
	}
	site.get_single.side_effect = docs.__getitem__
	assert apply_brand.apply_brand(brand) == []
	for doc in docs.values():
		doc.save.assert_not_called()


def test_only_the_documents_that_differ_are_saved(site, logo_file, brand):
	docs = {
		doctype: _doc_with(values)
		for doctype, values in apply_brand.wanted_settings(brand.name, URL, with_crm=True).items()
	}
	docs["System Settings"] = _doc_with({"app_name": "Frappe"})
	site.get_single.side_effect = docs.__getitem__
	assert apply_brand.apply_brand(brand) == ["System Settings"]
	logo_file.assert_called_once_with("acme-logo.png", b"png bytes")
	docs["System Settings"].update.assert_called_once_with(
		{"app_name": "Acme", "disable_standard_email_footer": 1}
	)
	docs["System Settings"].save.assert_called_once_with()
	docs["Website Settings"].save.assert_not_called()


def test_a_site_without_crm_never_opens_fcrm_settings(site, logo_file, brand):
	docs = {doctype: _doc_with({}) for doctype in ("System Settings", "Website Settings", "Navbar Settings")}
	site.get_single.side_effect = docs.__getitem__
	site.get_installed_apps.return_value = ["frappe", "erpnext", "hub_erp"]
	assert apply_brand.apply_brand(brand) == ["System Settings", "Website Settings", "Navbar Settings"]
	assert [call.args[0] for call in site.get_single.call_args_list] == list(docs)
