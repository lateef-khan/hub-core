# License: MIT
"""What a tracking provider is. Hub Core ships one (providers/easypost.py); a company app adds its own by listing its
class under `hub_erp_tracking_providers` in its hooks.py (registry.py), with no change here."""

from abc import ABC, abstractmethod

from hub_erp.shipping.tracking import settings
from hub_erp.shipping.tracking.types.carrier import Carrier
from hub_erp.shipping.tracking.types.tracking import Tracking


class TrackingProvider(ABC):
	"""A service that gives the live status of a tracking number. `track` either answers or raises `TrackingError`."""

	# The name the answer gives as its `provider`, and the provider's name in Tracking Settings (settings.py).
	name = ""
	# True when it cannot answer without an API key: Tracking Settings refuses an enabled row with none (settings_check.py).
	needs_key = True

	@property
	def key(self) -> str:
		"""The provider's secret key from its row in Tracking Settings; blank when the row has none. It never leaves the
		server."""
		return settings.key_of(self.name)

	def is_set_up(self) -> bool:
		"""True when it may be asked. By default, when it has a key (or needs none): no key, and the answer is the link
		only."""
		return bool(self.key) or not self.needs_key

	def tracks(self, carrier: Carrier | None) -> bool:
		"""True when it can track a number of `carrier`. `carrier` is None when Hub Core found none: a provider
		that finds the carrier itself says True."""
		return carrier is not None

	@abstractmethod
	def track(self, number: str, carrier: Carrier | None) -> Tracking:
		"""The live status of `number`: the status, the estimated delivery and the events, newest first. It may set
		`carrier` (a key of carriers.py, or its own) when the caller gave none. Hub Core fills the link, the provider,
		the last update when it is left empty, and the time."""
