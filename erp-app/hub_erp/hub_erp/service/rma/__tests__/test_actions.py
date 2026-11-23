# License: MIT

from types import SimpleNamespace
from unittest import mock

import pytest

from hub_erp.service.rma import actions as module
from hub_erp.service.rma import rule


class Return:
	"""A return the builder makes: it records the `rma` it held when it was inserted."""

	def __init__(self):
		self.name = "RET-1"
		self.rma_at_insert = None

	def update(self, values):
		pass

	def insert(self):
		self.rma_at_insert = getattr(self, "rma", None)


@pytest.fixture
def site():
	made = Return()
	line = SimpleNamespace(idx=1)
	rma = SimpleNamespace(name="RMA-2026-00007", company="Co")
	with (
		mock.patch.object(module, "frappe"),
		mock.patch.object(module, "make_return_doc", return_value=made),
		mock.patch.object(module, "_authorized", return_value=rma),
		mock.patch.object(module, "_pick", return_value=[line]),
		mock.patch.object(module, "_outcome", return_value=rule.REFUND),
		mock.patch.object(module, "_sold_on", return_value=(module.DELIVERY_NOTE, "DN-1")),
		mock.patch.object(module, "_invoice_of", return_value="SINV-1"),
		mock.patch.object(module, "_keep_units"),
		mock.patch.object(module, "_record"),
		mock.patch.object(module, "_made"),
	):
		yield made


def test_a_return_that_takes_the_unit_back_carries_its_rma_when_it_is_saved(site):
	module.receive("RMA-2026-00007")
	assert site.rma_at_insert == "RMA-2026-00007"


def test_a_credit_note_carries_its_rma_when_it_is_saved(site):
	module.make_credit_note("RMA-2026-00007")
	assert site.rma_at_insert == "RMA-2026-00007"
