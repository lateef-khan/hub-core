# Outside-service clients are production SDKs

Every package that talks to an outside service (Chatwoot, Twenty, and any later one) is shaped like a published C# SDK, not like the app code it came from. One root client exposes resource groups named after the service's own API (`client.Conversations.GetAsync`), models mirror the service's JSON, one exception type carries the HTTP status and is thrown for every failed call, including a success reply the SDK cannot read, and separate vendor APIs (Chatwoot's Application, Platform and Public APIs) get separate surfaces. Hub ideas such as the Desk, channel stamps, note markers or handing a chat to staff never enter an SDK; Hub Core builds them on top. This replaces SpiritAI's rule that a vendor client is one class with one flat public surface, which suited an app but not a reusable package.

> Superseded in part by ADR 0015: the C# libraries this describes are deleted. Read its ports, packages and calls as history.
