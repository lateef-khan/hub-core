# License: MIT
"""Each address service has a circuit breaker (pybreaker), so a service that does not answer is passed over for
RESET_SECONDS: a person typing does not wait for it on every key, and a job does not spend its tries on it.

- The breaker opens after FAIL_MAX calls in a row that got no answer (a timeout, no network, a server error), or at once
  when the service itself says no (out of credit, too many calls, a refused key): asking again soon will not help.
- Its state is in Frappe's cache Redis, so every web and worker process shares it, and a long job sees it open and
  close on time.
- After RESET_SECONDS one call is let through. An answer closes the breaker; no answer opens it again.

When a breaker opens, the admins (the roles of the table's `outage_alerts` row, System Manager unless the company app
names others, `access/choices.py`) get one alert in Frappe's notifications that says why (`FailureKind`),
not one per call. It is queued at once, not after the commit, so the rollback of a failed job or request does not drop
it, and it is logged at the ERROR level, which production keeps. The alert comes again only after the service has
answered once more, or a day later if it never does.
"""

from collections.abc import Callable
from datetime import UTC, datetime

import frappe
import pybreaker
from frappe import _
from frappe.utils import escape_html
from frappe.utils.user import get_users_with_role

from hub_erp.access.choices import OUTAGE_ALERTS, roles_for
from hub_erp.geolocation.types.failure_kind import FailureKind
from hub_erp.geolocation.types.service_error import ServiceError

FAIL_MAX = 3
RESET_SECONDS = 10 * 60
ALERTED_SECONDS = 24 * 3600
BREAKER = "hub_erp_address_service_breaker"
ALERTED = "hub_erp_address_service_alerted"
SETTINGS = "Geolocation Settings"
NOTIFY = "frappe.desk.doctype.notification_log.notification_log.make_notification_logs"


def ask[Answer](name: str, call: Callable[[], Answer], standby: Callable[[], str]) -> Answer:
	"""`call()`, the call of service `name`, through its breaker. `standby()` names the service asked next, for the
	alert. Raises `pybreaker.CircuitBreakerError` when the breaker is open and the service was not asked, and the
	`ServiceError` of a call that got no answer."""
	alerts = Alerts(name, standby)
	breaker = pybreaker.CircuitBreaker(
		fail_max=FAIL_MAX,
		reset_timeout=RESET_SECONDS,
		listeners=[alerts],
		state_storage=storage(name),
		name=name,
		# Only a service that did not answer moves the breaker; any other error (a bug) goes on to the caller.
		exclude=[lambda error: not isinstance(error, ServiceError)],
		# The service's own error goes on, so the caller and the alert know why.
		throw_new_error_on_trip=False,
	)
	try:
		return breaker.call(call)
	except ServiceError as error:
		if error.kind and error.kind.lasts and breaker.current_state != pybreaker.STATE_OPEN:
			breaker.open()

		raise


def seconds_left(name: str) -> float:
	"""How long the breaker of `name` stays open; 0 when it lets a call through."""
	state = storage(name)
	opened_at = state.opened_at
	if state.state != pybreaker.STATE_OPEN or not opened_at:
		return 0

	return max((opened_at - datetime.now(UTC)).total_seconds() + RESET_SECONDS, 0)


def storage(name: str) -> pybreaker.CircuitRedisStorage:
	# Frappe's key names the site, so each site has its own breakers. It is bytes; pybreaker joins text.
	namespace = frappe.cache.make_key(f"{BREAKER}:{name}").decode()

	return pybreaker.CircuitRedisStorage(pybreaker.STATE_CLOSED, frappe.cache, namespace=namespace)


class Alerts(pybreaker.CircuitBreakerListener):
	"""Tells the admins when this process opens the breaker of `name`, and forgets the alert when it closes."""

	def __init__(self, name: str, standby: Callable[[], str]):
		self.name = name
		self.standby = standby
		self.error: ServiceError | None = None

	def failure(self, cb, exc) -> None:
		if isinstance(exc, ServiceError):
			self.error = exc

	def state_change(self, cb, old_state, new_state) -> None:
		if new_state.name == pybreaker.STATE_CLOSED:
			answered(self.name)
			return

		# Opened here by a call of this process; a breaker another process opened is that one's to tell.
		if new_state.name == pybreaker.STATE_OPEN and self.error:
			went_down(self.name, self.error, self.standby())


def went_down(name: str, error: ServiceError, standby: str) -> None:
	"""Tells the admins, the first time in this outage, that `name` went down; `standby` is the service asked next."""
	# Set only when not set yet (Redis SET NX), so two processes opening the breaker at once send one alert.
	key = f"{ALERTED}:{name}"
	if not frappe.cache.set(frappe.cache.make_key(key), 1, ex=ALERTED_SECONDS, nx=True):
		return

	message = alert_text(name, error, standby)
	logger = frappe.logger("hub_erp.geolocation")
	logger.error(f"{message} ({error})")
	try:
		frappe.enqueue(
			NOTIFY,
			doc=frappe._dict(
				type="Alert",
				document_type=SETTINGS,
				document_name=SETTINGS,
				subject=message,
				email_content=f"{message}<br>{escape_html(str(error))}",
			),
			users=admins(),
			enqueue_after_commit=False,
		)
	except Exception:
		# The call goes on to the next service; the next outage tries the alert again.
		frappe.cache.delete_value(key)
		logger.exception(f"The alert of {name} could not be queued")


def admins() -> list[str]:
	"""The people of the `outage_alerts` roles, each once."""
	return list(
		dict.fromkeys(user for role in roles_for(OUTAGE_ALERTS) for user in get_users_with_role(role))
	)


def answered(name: str) -> None:
	"""`name` answered after an outage: the next outage gets its own alert."""
	frappe.cache.delete_value(f"{ALERTED}:{name}")


def alert_text(name: str, error: ServiceError, standby: str) -> str:
	trouble = trouble_text(name, error.kind)
	if standby:
		return f"{trouble} {_('{0} is in use.').format(standby)}"

	return (
		f"{trouble} {_('No other address service is left, so address boxes are plain text boxes for now.')}"
	)


def trouble_text(name: str, kind: FailureKind | None) -> str:
	match kind:
		case FailureKind.OUT_OF_CREDIT:
			return _("{0} is out of credit.").format(name)
		case FailureKind.RATE_LIMIT:
			return _("{0} refuses more calls for now (too many calls).").format(name)
		case FailureKind.REFUSED_KEY:
			return _("{0} refused its API key.").format(name)
		case FailureKind.TIMEOUT:
			return _("{0} did not answer in time.").format(name)
		case FailureKind.SERVER_ERROR:
			return _("{0} has a server error.").format(name)
		case _:
			return _("{0} is not answering.").format(name)
