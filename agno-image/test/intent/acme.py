"""The made-up company of the intent tests: its router folder (acme/), its two tiny models (models/), and a fake of
its ERP methods.

The fake checks the caller as a company's method does: the caller's phone alone gives the case of its owner; another
phone needs the case number and the last name on the account; an invoice needs its number and the last name.
"""

from pathlib import Path
from typing import Any

from hub_agno.intent.types.method_error import MethodError

FOLDER = Path(__file__).parent / "acme"
MODELS = Path(__file__).parent / "models"

OWNER_PHONE = "+15550001111"
CASE = {"case": "100200-1", "status": "waiting for parts", "last_name": "garcia"}
INVOICE = {"invoice_no": "1234567", "total": "$412.40", "last_name": "nguyen"}
BELT = {"part": "drive belt", "part_no": "P-1102", "price": "$89.00"}


def named(last_name: str | None, wanted: str) -> bool:
	return bool(last_name) and last_name.lower().split()[-1] == wanted


def case_status(
	number: str | None = None, phone: str | None = None, last_name: str | None = None
) -> dict[str, Any]:
	if phone == OWNER_PHONE and number in (None, CASE["case"]):
		return {"found": True, "case": CASE["case"], "status": CASE["status"]}

	if number is None:
		return {"ask": "order_no"}

	if last_name is None:
		return {"ask": "last_name"}

	if number == CASE["case"] and named(last_name, CASE["last_name"]):
		return {"found": True, "case": CASE["case"], "status": CASE["status"]}

	return {"found": False}


def invoice(
	number: str | None = None, phone: str | None = None, last_name: str | None = None
) -> dict[str, Any]:
	if number is None:
		return {"ask": "invoice_no"}

	if last_name is None:
		return {"ask": "last_name"}

	if number == INVOICE["invoice_no"] and named(last_name, INVOICE["last_name"]):
		return {"found": True, "invoice_no": number, "total": INVOICE["total"]}

	return {"found": False}


def part_price(part: str) -> dict[str, Any]:
	return {"found": True, **BELT} if "belt" in part else {"found": False}


def is_case(value: str) -> dict[str, Any]:
	return {"found": value == CASE["case"]}


METHODS = {
	"acme_custom.orders.case_status": case_status,
	"acme_custom.orders.is_case": is_case,
	"acme_custom.invoices.invoice": invoice,
	"acme_custom.parts.part_price": part_price,
}


class AcmeErp:
	"""The fake ERP methods, as the router calls them. It keeps each call; a method in `down` fails."""

	def __init__(self, down: tuple[str, ...] = ()) -> None:
		self.calls: list[tuple[str, dict[str, Any]]] = []
		self.down = down

	async def __call__(self, method: str, args: dict[str, Any]) -> dict[str, Any]:
		self.calls.append((method, args))

		if method in self.down or method not in METHODS:
			raise MethodError(f"{method}: the ERP could not be reached")

		return METHODS[method](**args)
