# License: MIT
"""Kept only so SpiritAI's `from hub_erp.hub_api.rights import ALL_RIGHTS` still works. The rights code lives in
`access/rights.py`; delete this file once SpiritAI imports from there."""

from hub_erp.access.rights import ALL_RIGHTS

__all__ = ["ALL_RIGHTS"]
