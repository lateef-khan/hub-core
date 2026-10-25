"""
title: Model tools on API calls
description: Gives an API call the tools saved on its model, the same as the chat screen does.
"""


class Filter:
    def inlet(self, body: dict, __model__: dict | None = None) -> dict:
        # Open WebUI may pass no model, and a model with `meta: null`.
        info = (__model__ or {}).get("info") or {}
        saved = (info.get("meta") or {}).get("toolIds") or []
        if saved and not body.get("tool_ids"):
            body["tool_ids"] = list(saved)
        return body
