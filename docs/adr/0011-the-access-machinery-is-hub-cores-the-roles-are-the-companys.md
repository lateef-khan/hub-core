# The access machinery is Hub Core's, the roles are the company's

ADR 0002 kept sign-in and roles out of Hub Core and left every Implementation to write its own access code. ADR 0009 then made the ERP the front door, so every Implementation's access code came out the same: read the ERP user, turn its roles into Permissions, put them on the signed-in principal as claims, make a policy for each, answer `GET /v1/me`, and pick the Agent by the strongest Permission. The first company wrote all of it, and the next company would have copied it.

Hub Core now ships that as `AddErpAccess<TPermission>`. The company gives only data: its Permissions as an enum (strongest first), which ERP role gives which Permission, which AgentCore entry each Agent Permission runs, a cookie name and a client id. A Permission travels in claims, policy names and `GET /v1/me` as its key: the member's `[JsonStringEnumMemberName]` name when it has one, so a company keeps the keys its database and web app already use, and the member's name otherwise. The web package ships the other half, `AuthGate`, which asks `GET /v1/me` before it draws the app. The ports stay: `UseEntryAgentPicker<T>` still replaces the picker, and Hub Core still knows no role, Permission or entry by name. We chose this over keeping the code in each Implementation (a copy that drifts) and over a Permission port that every Hub Core feature calls (no Hub Core route asks for a Permission yet, so the port would have no caller).

This amends ADR 0002: Hub Core owns how access works, and the Implementation owns what it is called.

> Superseded in part by ADR 0015: the C# libraries this describes are deleted. Read its ports, packages and calls as history.
