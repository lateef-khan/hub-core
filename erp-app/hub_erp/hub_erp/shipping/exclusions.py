# License: MIT
"""The extension point of the ship queue: a company app can leave out orders that someone else ships.

The app lists functions in its `hooks.py`, under `hub_erp_ship_queue_exclusions`, as dotted paths:

    hub_erp_ship_queue_exclusions = ["my_app.shipping.leave_out.ships_elsewhere"]

Each time the queue works out an order's stage (`orders.py`), it calls each function with the order's name and
its `OrderState`, and the function returns True to leave the order out. If any function returns True, the
order's stage is stored as "not in the queue": it shows in no queue tab, gets no pick sheet, and Automatic
reserve skips it. The stage the order would otherwise have is not kept.

A function is called for each order, so it has to be quick. One that raises stops that order's save: a broken
rule never lets an order into the queue that it should have kept out.
"""

from hub_erp.shipping.types.order_state import OrderState
from hub_erp.shared.company_hooks import hook_functions

HOOK = "hub_erp_ship_queue_exclusions"


def left_out_of_queue(name: str, state: OrderState) -> bool:
	"""True when any of the company's functions leaves the order out of the queue."""
	return any(rule(name, state) for rule in hook_functions(HOOK))
