# License: MIT
"""`/shop_script_messages.js`: the translations of hub_erp's web scripts, in the visitor's language
(shop/script_messages.py). The framework renders it with the template next to it."""

from hub_erp.shop import script_messages

no_cache = 1
sitemap = 0


def get_context(context):
	context.messages = script_messages.translated_script_strings()
	return context
