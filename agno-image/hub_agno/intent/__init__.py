"""The intent router: a company's router folder and models made into an Agno workflow with `intent_router`. The
parts: the classifier, the folder's shapes, the routing rule, the templates, the folder check, the steps and the
agent. `python -m app.intent_check` checks a company's folder.
"""

from hub_agno.intent.intent_router import intent_router

__all__ = ["intent_router"]
