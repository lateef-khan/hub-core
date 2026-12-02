# License: MIT
"""The cleaner gives every service's place one style. The state is the code of ISO 3166-2 (`US-OH` Ohio is stored `OH`,
`DE-BB` Brandenburg is stored `BB`). The US rules are USPS Publication 28 (https://pe.usps.com/text/pub28/welcome.htm):
Appendix C1 for the street types, section 233 for the direction words, and the ZIP+4 form 12345-6789. The ERP names the US
"United States" in its Country list."""

import json
from pathlib import Path

import pytest

from hub_erp.geolocation.normalize import normalize
from hub_erp.geolocation.types.place import Place
from hub_erp.state_list import load
from hub_erp.state_list.states import resolve


def place(**values):
	fields = {
		"service": "",
		"id": "1",
		"label": "",
		"line1": "",
		"city": "",
		"county": "",
		"state": "",
		"postcode": "",
		"country": "United States of America",
		"country_code": "us",
		"lat": 40.0,
		"lng": -83.0,
	}
	fields.update(values)
	return Place(**fields)


ERPNEXT_COUNTRIES = {"US": "United States", "DE": "Germany"}
ISO_ROWS = [tuple(row) for row in json.loads(Path(load.DATA).read_text(encoding="utf-8"))["subdivisions"]]


def iso_state(country_code, state):
	"""What Hub Core's list gives: the real ISO 3166-2 rows of the country."""
	rows = [row for row in ISO_ROWS if row[0].startswith(f"{country_code}-")]
	return resolve(state, country_code, rows) or None


def cleaned(**values):
	return normalize(
		place(**values), "Geoapify", lambda code, name: ERPNEXT_COUNTRIES.get(code, ""), iso_state
	)


@pytest.mark.parametrize(
	("state", "code"),
	[("Ohio", "OH"), ("New York", "NY"), ("District of Columbia", "DC"), ("Puerto Rico", "PR"), ("wa", "WA")],
)
def test_a_us_state_is_its_two_letter_code(state, code):
	assert cleaned(state=state).state == code


@pytest.mark.parametrize(
	("postcode", "zip_code"),
	[
		("43210", "43210"),
		("432101234", "43210-1234"),
		("43210-1234", "43210-1234"),
		("43210 1234", "43210-1234"),
	],
)
def test_a_us_zip_is_five_digits_or_zip_plus_four(postcode, zip_code):
	assert cleaned(postcode=postcode).postcode == zip_code


@pytest.mark.parametrize(
	("line", "street"),
	[
		("411 Woody Hayes Drive", "411 Woody Hayes Dr"),
		("350 5th Avenue", "350 5th Ave"),
		("100 North Main Street", "100 N Main St"),
		("1600 Pennsylvania Avenue Northwest", "1600 Pennsylvania Ave NW"),
		("1313 Broadway", "1313 Broadway"),
		("12 Park Lane", "12 Park Ln"),
	],
)
def test_a_us_street_has_its_type_and_direction_short(line, street):
	assert cleaned(line1=line).line1 == street


def test_the_country_is_erpnexts_own_name_for_it():
	assert cleaned().country == "United States"


def test_a_country_erpnext_does_not_know_keeps_the_services_name():
	assert cleaned(country="Atlantis", country_code="zz").country == "Atlantis"


def test_a_state_in_another_country_is_its_iso_code_too():
	assert cleaned(state="Brandenburg", country="Germany", country_code="de").state == "BB"


def test_a_state_the_list_does_not_have_is_kept_as_the_service_gave_it():
	assert cleaned(state="Texsa").state == "Texsa"


def test_an_address_in_another_country_keeps_its_own_style():
	found = cleaned(
		line1="Brandenburger Straße",
		state="Brandenburg",
		postcode="14467",
		country="Germany",
		country_code="de",
	)

	assert (found.line1, found.state, found.postcode, found.country) == (
		"Brandenburger Straße",
		"BB",
		"14467",
		"Germany",
	)


def test_text_has_one_space_between_words_and_the_place_names_its_service():
	found = cleaned(line1="  1313   Broadway ", city=" Tacoma ")

	assert (found.line1, found.city, found.service, found.country_code) == (
		"1313 Broadway",
		"Tacoma",
		"Geoapify",
		"US",
	)
