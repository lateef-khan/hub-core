# License: MIT
"""The catalog rule: which Items the shop lists, set in Shop Catalog Settings.

Webshop lists an Item when it has a published Website Item. This rule makes and publishes those Website Items. The
settings hold rows. A row takes the enabled Items of its Item Groups (and their subgroups), that match its item
filters, and that are on the BOM of an Item that matches its BOM filters (`catalog_filters`: the framework's own filters, on
any Item field). An Item is in the rule when any row takes it. With "Only items with a price" it must also have a price
for every shopper today in the shop's Price List (Webshop Settings). It builds on Webshop: `make_website_item` makes the
record, and Webshop's own Item hook already unpublishes the Website Item of a disabled Item.

What it does to a Website Item depends on who made it. The rule marks the ones it makes (`published_by_catalog_rule`,
a field on Website Item):

| Item                      | Website Item                    | The rule                                  |
| ------------------------- | ------------------------------- | ----------------------------------------- |
| in the rule               | none                            | makes it, marked, published               |
| in the rule               | marked, unpublished             | publishes it                              |
| not in the rule           | marked, published               | unpublishes it                            |
| any                       | not marked (made by a person)   | nothing: it stays as the person left it   |

With a Website Warehouse in the settings, the rule also puts it on the Website Items it makes, and on a marked one
that has none (Webshop's stock read needs it: without one every part reads "Out of stock"). It never changes a
warehouse that is already there, or any warehouse of a Website Item a person made. A group warehouse works: the shop
reads the stock of every warehouse under it in one query for each part (`shop/group_stock.py`), where Webshop alone
runs one query for each warehouse under the group.

It never deletes a Website Item. No rows turns the rule off: it does nothing, on save and on "Publish now", so the
Website Items it made stay as they are. A person takes a marked Website Item over by unticking its mark.

It runs for one Item when the Item is saved or its price in the shop's Price List changes (`on_item_update`,
`on_price_change`), and for every Item in the background on "Publish now" (`publish_now`). A change to a BOM or to an
Item that a BOM filter matches reaches the parts on their next save or on "Publish now".
"""

from typing import NamedTuple

import frappe
from frappe import _
from frappe.utils import getdate
from frappe.utils.nestedset import get_descendants_of
from webshop.webshop.doctype.website_item.website_item import make_website_item
from webshop.webshop.redisearch_utils import insert_item_to_index

from hub_erp.shop import catalog_filters

SETTINGS = "Shop Catalog Settings"
WEBSHOP_SETTINGS = "Webshop Settings"
ITEM = "Item"
ITEM_GROUP = "Item Group"
ITEM_PRICE = "Item Price"
WEBSITE_ITEM = "Website Item"
MARK = "published_by_catalog_rule"
JOB = "hub_erp.shop.catalog_rule.publish_and_tell"
JOB_ID = "hub_erp_shop_catalog_publish"
TIMEOUT_SECONDS = 7200
COMMIT_EVERY = 100
SAVEPOINT = "catalog_rule_item"

# An Item Group name that no group has: a row whose groups are all gone takes nothing.
NO_GROUP = "\x00"

CREATE = "create"
PUBLISH = "publish"
UNPUBLISH = "unpublish"
FILL_WAREHOUSE = "fill_warehouse"


class Row(NamedTuple):
	"""One row of the settings: the Item Groups, subgroups included (empty: any group), the filters on the Item itself,
	and the filters on the Items whose BOM the Item must be on (empty: no such filter)."""

	item_groups: tuple[str, ...] = ()
	item_filters: tuple[tuple, ...] = ()
	parent_filters: tuple[tuple, ...] = ()


class Rule(NamedTuple):
	"""The rows (an Item is in the rule when any takes it), the Price List an Item must have a price in (None: no price
	needed), and the Website Warehouse for the Website Items the rule makes (None: the rule sets none)."""

	rows: tuple[Row, ...]
	price_list: str | None
	website_warehouse: str | None = None


class WebsiteItemState(NamedTuple):
	name: str
	published: bool
	marked: bool
	warehouse: str | None = None


class Counts(NamedTuple):
	published: int = 0
	unpublished: int = 0
	warehoused: int = 0
	failed: int = 0


def action_for(
	wanted: bool, website_item: WebsiteItemState | None, website_warehouse: str | None = None
) -> str | None:
	"""What the rule does to one Item's Website Item: CREATE, PUBLISH, UNPUBLISH, FILL_WAREHOUSE (a marked one with no
	warehouse, when the rule has one), or None for nothing."""
	if website_item is None:
		return CREATE if wanted else None
	if not website_item.marked:
		return None
	if wanted and not website_item.published:
		return PUBLISH
	if not wanted and website_item.published:
		return UNPUBLISH
	if website_warehouse and not website_item.warehouse:
		return FILL_WAREHOUSE
	return None


def plan(
	wanted: set[str], website_items: dict[str, WebsiteItemState], website_warehouse: str | None = None
) -> dict[str, str]:
	"""The action for each Item that needs one."""
	actions = {}
	for item_code in sorted(wanted | website_items.keys()):
		action = action_for(item_code in wanted, website_items.get(item_code), website_warehouse)
		if action:
			actions[item_code] = action
	return actions


def read_rule() -> Rule | None:
	"""The saved rule, or None while it is off (no row in the list)."""
	settings = frappe.get_cached_doc(SETTINGS)
	rows = [row for row in (_read_row(saved) for saved in settings.rows) if row]
	if not rows:
		return None
	price_list = None
	if settings.only_items_with_a_price:
		price_list = frappe.db.get_single_value(WEBSHOP_SETTINGS, "price_list")
		if not price_list:
			frappe.throw(
				_('Set the Price List in Webshop Settings first: "Only items with a price" reads it.')
			)
	return Rule(tuple(rows), price_list, settings.website_warehouse or None)


def _read_row(saved) -> Row | None:
	"""A saved row as a `Row`. A row with no group and no filter would take every Item, and the settings refuse it, so
	one that is there anyway takes none."""
	groups = catalog_filters.item_group_names(saved.item_groups)
	item_filters = catalog_filters.parse(saved.item_filters)
	parent_filters = catalog_filters.parse(saved.parent_filters)
	if not (groups or item_filters or parent_filters):
		return None
	# Groups that no longer exist leave the row taking nothing, not every Item.
	return Row(
		tuple(with_subgroups(groups) or [NO_GROUP]) if groups else (),
		tuple(map(tuple, item_filters)),
		tuple(map(tuple, parent_filters)),
	)


def with_subgroups(groups: list[str]) -> list[str]:
	"""The groups and every group below them, by the framework's own tree walk. A group that does not exist is left out."""
	names = set()
	for group in groups:
		if frappe.db.exists(ITEM_GROUP, group):
			names.add(group)
			names.update(get_descendants_of(ITEM_GROUP, group, ignore_permissions=True))
	return sorted(names)


def wanted_items(rule: Rule) -> set[str]:
	"""Every enabled Item that any row takes, with a price in the Price List when the rule asks for one."""
	codes = set()
	for row in rule.rows:
		codes |= row_items(row)
	if rule.price_list:
		codes &= priced_items(rule.price_list)
	return codes


def row_items(row: Row) -> set[str]:
	"""The enabled Items one row takes: its groups, its item filters, and the parts of the Items its BOM filters match."""
	filters = [[ITEM, "disabled", "=", 0], *map(list, row.item_filters)]
	if row.item_groups:
		filters.append([ITEM, "item_group", "in", list(row.item_groups)])
	codes = catalog_filters.matching_items(filters)
	if codes and row.parent_filters:
		codes &= catalog_filters.parts_of_items_matching(list(map(list, row.parent_filters)))
	return codes


def priced_items(price_list: str, item_code: str | None = None) -> set[str]:
	"""The Items with a price for every shopper today: an Item Price in the Price List greater than zero, for no one
	Customer, from no date or from today or before, and up to no date or to today or after."""
	filters = {"price_list": price_list, "price_list_rate": [">", 0]}
	if item_code is not None:
		filters["item_code"] = item_code
	today = getdate()
	rows = frappe.get_all(
		ITEM_PRICE, filters=filters, fields=["item_code", "customer", "valid_from", "valid_upto"]
	)
	return {
		row.item_code
		for row in rows
		if not row.customer
		and (not row.valid_from or row.valid_from <= today)
		and (not row.valid_upto or row.valid_upto >= today)
	}


def is_wanted(rule: Rule, item_code: str) -> bool:
	"""`wanted_items` for one Item."""
	item = frappe.db.get_value(ITEM, item_code, ["disabled", "item_group"], as_dict=True)
	if not item or item.disabled:
		return False
	if rule.price_list and item_code not in priced_items(rule.price_list, item_code):
		return False
	return any(row_takes(row, item.item_group, item_code) for row in rule.rows)


def row_takes(row: Row, item_group: str, item_code: str) -> bool:
	"""Whether one row takes one enabled Item. The cheap tests come first."""
	if row.item_groups and item_group not in row.item_groups:
		return False
	if not catalog_filters.item_matches(list(map(list, row.item_filters)), item_code):
		return False
	return not row.parent_filters or catalog_filters.is_part_of_items_matching(
		list(map(list, row.parent_filters)), item_code
	)


def website_item_states(item_codes: list[str] | None = None) -> dict[str, WebsiteItemState]:
	filters = {"item_code": ["in", item_codes]} if item_codes is not None else {}
	rows = frappe.get_all(
		WEBSITE_ITEM,
		filters=filters,
		fields=["name", "item_code", "published", "website_warehouse", MARK],
	)
	return {
		row.item_code: WebsiteItemState(row.name, bool(row.published), bool(row[MARK]), row.website_warehouse)
		for row in rows
	}


def apply_action(
	item_code: str,
	action: str,
	website_item_name: str | None = None,
	website_warehouse: str | None = None,
) -> None:
	"""Makes, publishes or unpublishes one Website Item, and gives it the rule's Website Warehouse when it has none. It runs as whoever saved the Item, who may not be allowed to
	make a Website Item, so the permission check is off for these records."""
	if action == CREATE:
		website_item = make_website_item(frappe.get_doc(ITEM, item_code), save=False)
		website_item.set(MARK, 1)
		if website_warehouse:
			website_item.website_warehouse = website_warehouse
		website_item.flags.ignore_permissions = True
		website_item.insert()
		insert_item_to_index(website_item)
		return
	website_item = frappe.get_doc(WEBSITE_ITEM, website_item_name)
	if action != FILL_WAREHOUSE:
		website_item.published = int(action == PUBLISH)
	if website_warehouse and not website_item.website_warehouse:
		website_item.website_warehouse = website_warehouse
	website_item.flags.ignore_permissions = True
	website_item.save()


def apply_to_items(item_codes: list[str]) -> None:
	"""Brings the Website Items of these Items to the rule."""
	rule = read_rule()
	if rule is None:
		return
	states = website_item_states(item_codes)
	for item_code in item_codes:
		state = states.get(item_code)
		action = action_for(is_wanted(rule, item_code), state, rule.website_warehouse)
		if action:
			apply_action(item_code, action, state.name if state else None, rule.website_warehouse)


def _skip_for_bulk_work() -> bool:
	return bool(frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch)


def _apply_without_blocking(item_codes: list[str]) -> None:
	"""A shop side effect must not stop a person saving an Item or a price: a failure goes to the Error Log, and
	"Publish now" puts it right. What the rule wrote before the failure is rolled back, and the person's save stays.
	Only the messages the rule queued are dropped, so the person sees no error dialog and keeps the save's own."""
	frappe.db.savepoint(SAVEPOINT)
	messages_before = len(frappe.local.message_log)
	try:
		apply_to_items(item_codes)
	except Exception:  # noqa: BLE001 - see the docstring
		frappe.db.rollback(save_point=SAVEPOINT)
		del frappe.local.message_log[messages_before:]
		frappe.log_error(title=f"Shop catalog rule failed for {', '.join(item_codes)}")


def on_item_update(doc, method=None) -> None:
	"""The `on_update` hook of Item. Webshop's own hook runs first (it unpublishes the Website Item of a disabled Item)."""
	if _skip_for_bulk_work():
		return
	_apply_without_blocking([doc.name])
	# A new Website Item makes Webshop write the Item's `published_in_website`, which changes its `modified`. The form
	# gets this doc back, so give it that time, or the person's next save is refused as "modified after you opened it".
	doc.modified = frappe.db.get_value(ITEM, doc.name, "modified")


def on_price_change(doc, method=None) -> None:
	"""The `on_update` and `after_delete` hook of Item Price. A price in another Price List cannot change the rule."""
	if _skip_for_bulk_work():
		return
	before = doc.get_doc_before_save()
	touched = [doc] + ([before] if before else [])
	shop_price_list = frappe.db.get_single_value(WEBSHOP_SETTINGS, "price_list")
	if not shop_price_list or not any(price.price_list == shop_price_list for price in touched):
		return
	_apply_without_blocking(sorted({price.item_code for price in touched if price.item_code}))


def publish_all() -> Counts:
	"""The rule over every Item. Commits as it goes, so a stopped job keeps its progress, and a second run finishes it.
	An Item that fails is rolled back, goes to the Error Log and is counted, and the job goes on to the next one."""
	rule = read_rule()
	if rule is None:
		return Counts()
	states = website_item_states()
	actions = plan(wanted_items(rule), states, rule.website_warehouse)
	published = unpublished = warehoused = failed = 0
	for done, (item_code, action) in enumerate(actions.items(), start=1):
		state = states.get(item_code)
		frappe.db.savepoint(SAVEPOINT)
		try:
			apply_action(item_code, action, state.name if state else None, rule.website_warehouse)
		except Exception:  # noqa: BLE001 - see the docstring
			frappe.db.rollback(save_point=SAVEPOINT)
			frappe.log_error(title=f"Shop catalog rule failed for {item_code}")
			failed += 1
		else:
			if action == UNPUBLISH:
				unpublished += 1
			elif action == FILL_WAREHOUSE:
				warehoused += 1
			else:
				published += 1
		if done % COMMIT_EVERY == 0:
			frappe.db.commit()
	return Counts(published, unpublished, warehoused, failed)


@frappe.whitelist()
def enqueue_publish_now() -> None:
	"""The "Publish now" button: runs `publish_all` in the background, and tells the user when it is done."""
	frappe.has_permission(SETTINGS, "write", throw=True)
	if read_rule() is None:
		frappe.throw(_("The rule is off: add a row to Publish rows first."))
	frappe.enqueue(JOB, queue="long", timeout=TIMEOUT_SECONDS, job_id=JOB_ID, deduplicate=True)


def publish_and_tell() -> None:
	"""The background job runs as the user who pressed the button, so the message goes to them. A run with failures
	is a warning."""
	counts = publish_all()
	frappe.db.commit()
	message = _("Catalog published. {0} published, {1} unpublished, {2} warehouse set.").format(
		counts.published, counts.unpublished, counts.warehoused
	)
	indicator = "green"
	if counts.failed:
		message += " " + _("{0} failed, see the Error Log.").format(counts.failed)
		indicator = "orange"
	frappe.publish_realtime(
		"msgprint",
		{"message": message, "indicator": indicator, "title": _("Publish now")},
		user=frappe.session.user,
	)
