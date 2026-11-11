# License: MIT


class PartnerRefused(Exception):
	"""Raised by a company's partner send or cancel function when the partner answered no: it will not take the work
	(an unknown item, an address it cannot ship to) or will not cancel it (it has shipped). Its message is the
	partner's reason. Hub Core does not try again; a person acts (`partner_send.py`)."""
