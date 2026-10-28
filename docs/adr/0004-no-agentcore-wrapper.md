# No wrapper over AgentCore; separate clients for Chatwoot and Twenty

Hub Core uses AgentCore directly. AgentCore is already our own framework package, so a wrapper would add a layer and give nothing back. Chatwoot and Twenty are outside HTTP APIs, so each gets its own client project, used like an SDK. GoTo is not part of Hub Core: Hub Core has a Phone System port, and the GoTo client lives in Spirit AI.

> Superseded in part by ADR 0015: the C# libraries this describes are deleted. Read its ports, packages and calls as history.
