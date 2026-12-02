# License: MIT
"""Two database indexes for the shop's product list, on every install and migrate of hub_erp (`hooks.py`).

On a database whose cache has lost the shop's pages, the list is slow because of how many pages it reads, not how much it
computes: on a shop of 9,083 parts a plain `count(*)` of the Website Items took 14.9 seconds the first time and 19
milliseconds the next. A call that picked a machine read about 220 pages from disk; with these two indexes it reads
about 70, and the plain list about 40 instead of 190.

- Website Item (`published`, `ranking`, `item_code`): Webshop's list is `where published = 1 order by ranking desc`
  with a page length, and the machine filter adds `item_code in (...)`. Without an index every call reads the whole
  table and sorts it. This one gives the order and holds every column of the count, so the count reads the index alone
  and a page stops after its last row.
- BOM Item (`parent`, `item_code`): the machine filter reads the part codes of a BOM (`parent = bom`, select
  `item_code`). The framework indexes `parent` alone, so each line is fetched from the table, scattered over the table by its
  random name. This one holds the part code, so the read stays inside the index.

An index is not data: a second run finds it and does nothing.
"""

import frappe

INDEXES = {
	"Website Item": ("shop_list_index", ["published", "ranking", "item_code"]),
	"BOM Item": ("shop_bom_parts_index", ["parent", "item_code"]),
}


def apply_shop_indexes() -> list[str]:
	"""Returns the indexes it made; a second run returns none."""
	made = []
	for doctype, (name, fields) in INDEXES.items():
		table = f"tab{doctype}"
		if frappe.db.has_index(table, name):
			continue
		frappe.db.add_index(doctype, fields, name)
		made.append(f"{doctype} index {name}")
	return made
