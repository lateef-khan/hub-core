# Sign-in and roles stay in the Implementation

Hub Core never knows how Callers sign in or how roles work. It asks the Implementation two things through ports: who the Caller is, and whether the Caller holds a Permission. Hub Core names the Permissions its own features need; the Implementation maps its roles onto them. This keeps Spirit's sign-in and role tables out of Hub Core, at the cost of one more seam that every Hub Core feature must go through. The Implementation signs its Persons in through its ERP (ADR 0009), not through a login page of the Hub's own. No Hub Core route checks a Permission yet, so the Permission port is not built until one does. The one place a route asks the Implementation who may do something is `GET /v1/hub/{app}/open`, which looks up an optional policy named `hub:open:{app}`; with none registered, any Person may.

> Amended by ADR 0011: Hub Core now ships the access machinery (claims, policies, `/v1/me`, the Agent picker) behind `AddErpAccess`. The Implementation still supplies every role, Permission and entry name.

> Superseded in part by ADR 0015: the C# libraries this describes are deleted. Read its ports, packages and calls as history.
