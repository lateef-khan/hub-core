# License: MIT
"""Checks of the Avalara provider against Avalara's sandbox. They are skipped unless the three sandbox settings are in the
environment, so the CI never calls Avalara:

    AVALARA_SANDBOX_ACCOUNT_ID=... AVALARA_SANDBOX_LICENSE_KEY=... AVALARA_SANDBOX_COMPANY_CODE=... \
        python -m pytest hub_erp/tax_service/__tests__/test_live_avalara.py

The key must be a sandbox one. An estimate records nothing in Avalara.
"""

import os

import pytest

from hub_erp.tax_service.providers.avalara import Avalara
from hub_erp.tax_service.types.provider_settings import ProviderSettings
from hub_erp.tax_service.types.tax_address import TaxAddress
from hub_erp.tax_service.types.tax_line import TaxLine
from hub_erp.tax_service.types.tax_request import TaxRequest

ACCOUNT_ID = os.environ.get("AVALARA_SANDBOX_ACCOUNT_ID")
LICENSE_KEY = os.environ.get("AVALARA_SANDBOX_LICENSE_KEY")
COMPANY_CODE = os.environ.get("AVALARA_SANDBOX_COMPANY_CODE")

pytestmark = pytest.mark.skipif(
	not (ACCOUNT_ID and LICENSE_KEY and COMPANY_CODE),
	reason="needs Avalara sandbox settings in the environment",
)


def test_an_estimate_for_a_washington_address_answers_a_tax():
	provider = Avalara(ProviderSettings(ACCOUNT_ID, LICENSE_KEY, COMPANY_CODE, "Sandbox"))
	request = TaxRequest(
		document_code="HUB-ERP-LIVE-CHECK",
		customer_code="LIVE-CHECK",
		date="2026-11-07",
		currency="USD",
		ship_from=TaxAddress("2000 Main St", "", "Irvine", "CA", "92614", "US"),
		ship_to=TaxAddress("1 Microsoft Way", "", "Redmond", "WA", "98052", "US"),
		lines=(TaxLine("1", "LIVE-1", "Live check", 1, 100.0, "P0000000"),),
	)

	answer = provider.estimate(request)

	assert answer.total_tax > 0
