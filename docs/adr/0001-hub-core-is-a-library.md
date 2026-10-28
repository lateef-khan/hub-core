# Hub Core is a library; the Implementation is the host

Hub Core ships as libraries (NuGet and npm packages). Each Implementation owns `Program.cs` and the web app, and calls into Hub Core to add its parts. We chose this over Hub Core as the host app that loads the Implementation as a plugin, because a plugin host is harder to build and harder to debug, and we have only one Implementation today. Like AgentCore, an Implementation builds against a local `../hub-core` checkout and CI builds against the published packages. Hub Core is private (AgentCore is public), so its packages go to a private feed and an Implementation's CI needs a read token.

> Superseded in part by ADR 0015: the C# libraries this describes are deleted. Read its ports, packages and calls as history.
