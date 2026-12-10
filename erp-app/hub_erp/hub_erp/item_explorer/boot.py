# License: MIT
"""What the Item Explorer's drawing shows, in the Desk's boot (`extend_bootinfo` in hooks.py), from the company app's
`hub_erp_hide_drawing_open_item` key (public/js/item_explorer.bundle.js reads it)."""

from hub_erp.shared.company_hooks import hook_flag

HIDE_OPEN_ITEM = "hub_erp_hide_drawing_open_item"


def extend_boot(bootinfo) -> None:
	"""Adds `hub_erp_item_explorer`: `{"open_item": bool}`, False when the company app hides the part card's "Open the
	Item" button."""
	bootinfo["hub_erp_item_explorer"] = {"open_item": not hook_flag(HIDE_OPEN_ITEM)}
