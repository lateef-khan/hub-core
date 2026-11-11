# License: MIT
"""The one cleaner: every service's `Place` comes out of `normalize` in the same style, so a suggestion, a pick and a
geocoded text read the same whichever service answered.

- Text: no spaces at the ends, one space between words.
- Country: ERPNext's own Country name, found by the 2-letter code (or by the name the service gave).
- A US address, by the USPS rules (Publication 28, https://pe.usps.com/text/pub28/welcome.htm):
  - state: the 2-letter code (Appendix B, "Two-Letter State and Possession Abbreviations");
  - zip: 5 digits, or ZIP+4 as 12345-6789;
  - street: the street type and the direction words short (Appendix C1, "Street Suffix Abbreviations", and section 233,
    "Directionals"), so "411 Woody Hayes Drive" is "411 Woody Hayes Dr". Written in Title case, as people type them.
- An address in another country keeps the state, postal code and street the service gave.
"""

import re
from collections.abc import Callable
from dataclasses import replace

from hub_erp.geolocation.types.place import Place

US = "US"

US_STATES = {
	"alabama": "AL",
	"alaska": "AK",
	"american samoa": "AS",
	"arizona": "AZ",
	"arkansas": "AR",
	"california": "CA",
	"colorado": "CO",
	"connecticut": "CT",
	"delaware": "DE",
	"district of columbia": "DC",
	"federated states of micronesia": "FM",
	"florida": "FL",
	"georgia": "GA",
	"guam": "GU",
	"hawaii": "HI",
	"idaho": "ID",
	"illinois": "IL",
	"indiana": "IN",
	"iowa": "IA",
	"kansas": "KS",
	"kentucky": "KY",
	"louisiana": "LA",
	"maine": "ME",
	"marshall islands": "MH",
	"maryland": "MD",
	"massachusetts": "MA",
	"michigan": "MI",
	"minnesota": "MN",
	"mississippi": "MS",
	"missouri": "MO",
	"montana": "MT",
	"nebraska": "NE",
	"nevada": "NV",
	"new hampshire": "NH",
	"new jersey": "NJ",
	"new mexico": "NM",
	"new york": "NY",
	"north carolina": "NC",
	"north dakota": "ND",
	"northern mariana islands": "MP",
	"ohio": "OH",
	"oklahoma": "OK",
	"oregon": "OR",
	"palau": "PW",
	"pennsylvania": "PA",
	"puerto rico": "PR",
	"rhode island": "RI",
	"south carolina": "SC",
	"south dakota": "SD",
	"tennessee": "TN",
	"texas": "TX",
	"utah": "UT",
	"vermont": "VT",
	"virgin islands": "VI",
	"virginia": "VA",
	"washington": "WA",
	"west virginia": "WV",
	"wisconsin": "WI",
	"wyoming": "WY",
}

# Appendix C1: the common street types, by their full name.
STREET_TYPES = {
	"alley": "Aly",
	"avenue": "Ave",
	"boulevard": "Blvd",
	"circle": "Cir",
	"court": "Ct",
	"cove": "Cv",
	"crossing": "Xing",
	"drive": "Dr",
	"expressway": "Expy",
	"freeway": "Fwy",
	"highway": "Hwy",
	"lane": "Ln",
	"parkway": "Pkwy",
	"place": "Pl",
	"plaza": "Plz",
	"point": "Pt",
	"road": "Rd",
	"route": "Rte",
	"square": "Sq",
	"street": "St",
	"terrace": "Ter",
	"trail": "Trl",
	"turnpike": "Tpke",
}

# Section 233: the direction words before or after the street name.
DIRECTIONS = {
	"north": "N",
	"south": "S",
	"east": "E",
	"west": "W",
	"northeast": "NE",
	"northwest": "NW",
	"southeast": "SE",
	"southwest": "SW",
}

ZIP = re.compile(r"^(\d{5})(?:-?(\d{4}))?$")


def normalize(place: Place, service: str, country_name: Callable[[str, str], str]) -> Place:
	"""`place` cleaned, marked as `service`'s. `country_name(code, name)` gives ERPNext's Country name, or blank."""
	text = {field: tidy(getattr(place, field)) for field in TEXT_FIELDS}
	code = text["country_code"].upper()
	is_us = code == US
	country = country_name(code, text["country"]) or text["country"]

	if is_us:
		text.update(
			state=us_state(text["state"]), postcode=us_zip(text["postcode"]), line1=us_street(text["line1"])
		)

	return replace(place, **{**text, "service": service, "country_code": code, "country": country})


TEXT_FIELDS = ("id", "label", "line1", "city", "county", "state", "postcode", "country", "country_code")


def tidy(text: str) -> str:
	return " ".join((text or "").split())


def us_state(state: str) -> str:
	"""The 2-letter code of a US state or possession; a code stays a code; a name not on the list is kept."""
	if len(state) == 2:
		return state.upper()

	return US_STATES.get(state.lower(), state)


def us_zip(postcode: str) -> str:
	"""12345, or 12345-6789; anything else is kept as given."""
	found = ZIP.match(postcode.replace(" ", ""))
	if not found:
		return postcode

	five, four = found.groups()
	return f"{five}-{four}" if four else five


def us_street(line: str) -> str:
	"""The house number and street with the street type and the direction words short."""
	words = line.split(" ")
	if not words or not words[0]:
		return line

	last = len(words) - 1
	# A direction after the street type ("Pennsylvania Avenue Northwest"): both are short.
	if last >= 2 and words[last].lower() in DIRECTIONS:
		words[last] = DIRECTIONS[words[last].lower()]
		last -= 1

	# The street type is the last word, never the only word of the name ("100 Avenue" is kept).
	if last >= 2 and words[last].lower() in STREET_TYPES and not words[last - 1].isdigit():
		words[last] = STREET_TYPES[words[last].lower()]

	# A direction before the name ("100 North Main Street"): after the house number, with a name after it.
	if len(words) >= 4 and words[0][:1].isdigit() and words[1].lower() in DIRECTIONS:
		words[1] = DIRECTIONS[words[1].lower()]

	return " ".join(words)
