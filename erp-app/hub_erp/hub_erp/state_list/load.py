# License: MIT
"""Loads the list of states and provinces into the ERP's Code List and Common Code, on every install and migrate of hub_erp
(`hooks.py`), the way the ERP loads `uom_data.json` and the framework loads `country_info.json`.

- The Code List "ISO 3166-2" is made when the site has none.
- Each subdivision in `data/iso_3166_2.json` that the Code List has no Common Code for is added: `common_code` is the full ISO
  code (`US-TX`) and `title` is the name (`Texas`).
- A row the site already has is never changed, so what staff edit stays. A row staff delete comes back on the next migrate.

The rows go in with one `bulk_insert` for the whole list: about 5,000 documents are too slow to save one by one. Nothing runs on
a row's save (it has no controller rule beyond its Applies To, which the rows leave empty).
"""

import json
from pathlib import Path

import frappe
from frappe.utils import now

DATA = Path(__file__).parent / "data" / "iso_3166_2.json"

CODE_LIST = "ISO 3166-2"
CANONICAL_URI = "urn:iso:std:iso:3166:-2"


def apply_state_list(data: dict | None = None) -> list[str]:
	"""The `after_install` and `after_migrate` hook. `data` is the file's content; the shipped file when not given."""
	data = data or json.loads(DATA.read_text(encoding="utf-8"))

	make_code_list(data)
	added = add_missing_rows(data["subdivisions"])

	return [f"{added} states and provinces added"]


def make_code_list(data: dict) -> None:
	if frappe.db.exists("Code List", CODE_LIST):
		return

	frappe.get_doc(
		{
			"doctype": "Code List",
			"__newname": CODE_LIST,
			"title": CODE_LIST,
			"version": data["version"],
			"canonical_uri": CANONICAL_URI,
			"publisher": "ISO 3166 Maintenance Agency",
			"url": data["source"],
			"description": f"States and provinces of every country. Data: iso-codes {data['version']} ({data['license']}).",
		}
	).insert(ignore_permissions=True)


def add_missing_rows(subdivisions: list[list[str]]) -> int:
	have = set(frappe.get_all("Common Code", filters={"code_list": CODE_LIST}, pluck="common_code"))
	missing = [(code, name) for code, name in subdivisions if code not in have]
	if not missing:
		return 0

	stamp = now()
	columns = [
		"name",
		"owner",
		"modified_by",
		"creation",
		"modified",
		"docstatus",
		"idx",
		"code_list",
		"canonical_uri",
		"common_code",
		"title",
	]
	rows = [
		(
			frappe.generate_hash(length=10),
			"Administrator",
			"Administrator",
			stamp,
			stamp,
			0,
			0,
			CODE_LIST,
			CANONICAL_URI,
			code,
			name,
		)
		for code, name in missing
	]
	frappe.db.bulk_insert("Common Code", columns, rows, chunk_size=1000)

	return len(missing)
