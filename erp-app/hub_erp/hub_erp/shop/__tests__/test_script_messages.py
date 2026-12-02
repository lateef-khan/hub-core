# License: MIT

from unittest import mock

import pytest

from hub_erp.shop import script_messages as module

# What the framework's extractor answers for a script: (file, string, context, line).
SCRIPT = [
	("a.js", "Fits {0} finished goods", None, 1),
	("a.js", "Show more", None, 2),
	("a.js", "Remove", "Chip", 3),
	("a.js", "Show more", None, 9),
]


@pytest.fixture(autouse=True)
def fresh_scan():
	module.script_strings.cache_clear()
	yield
	module.script_strings.cache_clear()


def translate(table):
	"""A stand-in for `_`: the table has "text" or "text:context" keys, as the framework's translation dict does."""

	def lookup(message, context=None):
		return table.get(f"{message}:{context}") or table.get(message) or message

	return lookup


def run(table):
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_messages_from_file", return_value=SCRIPT),
		mock.patch.object(module, "_", translate(table)),
	):
		frappe.get_hooks.return_value = ["/assets/hub_erp/js/a.js"]
		return module.translated_script_strings()


def test_a_translated_string_is_sent_under_its_own_text():
	assert run({"Fits {0} finished goods": "Fits {0} machines"}) == {
		"Fits {0} finished goods": "Fits {0} machines"
	}


def test_a_string_with_a_context_is_sent_under_text_colon_context():
	assert run({"Remove:Chip": "Take off", "Show more": "More"}) == {
		"Remove:Chip": "Take off",
		"Show more": "More",
	}


def test_nothing_translated_sends_nothing():
	assert run({}) == {}


def test_the_scripts_of_this_app_in_web_include_js_are_read_once_and_each_string_counts_once():
	with (
		mock.patch.object(module, "frappe") as frappe,
		mock.patch.object(module, "get_messages_from_file", return_value=SCRIPT) as read,
	):
		# The page that sends the strings is in the same hook and is not a file to read.
		frappe.get_hooks.return_value = ["/shop_script_messages.js", "/assets/hub_erp/js/a.js"]
		frappe.get_app_path.side_effect = lambda *parts: "/app/" + "/".join(parts)
		first = module.script_strings()
		module.script_strings()
	assert first == (("Fits {0} finished goods", None), ("Show more", None), ("Remove", "Chip"))
	read.assert_called_once_with("/app/hub_erp/public/js/a.js")
