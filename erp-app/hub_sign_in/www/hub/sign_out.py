# License: MIT
"""The `/hub/sign-out` page. Frappe finds its context here, so the work lives in `sign_out/`."""

from hub_sign_in.sign_out.get_context import get_context

__all__ = ["get_context", "no_cache"]

no_cache = 1
