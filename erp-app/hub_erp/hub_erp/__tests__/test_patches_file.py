# License: MIT
"""The framework's migrate reads both patch sections and raises when one header is missing."""

import configparser
from pathlib import Path

import pytest

PATCHES_FILE = Path(__file__).parents[1] / "patches.txt"


# Same parse as frappe.modules.patch_handler.parse_as_configfile, which is not importable here.
@pytest.mark.parametrize("section", ["pre_model_sync", "post_model_sync"])
def test_frappe_finds_both_patch_sections(section):
	parser = configparser.ConfigParser(allow_no_value=True, delimiters=("\0",))
	parser.optionxform = str
	parser.read(PATCHES_FILE)

	assert section in parser
