namespace HubCore.PublicChat;

/// <summary>What the widget needs to talk to the Desk as the Visitor. Nothing here is secret.</summary>
/// <param name="ChatwootBaseUrl">The Desk's address, which the Client API and the socket are under.</param>
/// <param name="ChatwootInboxIdentifier">The inbox's public identifier, which the Client API is addressed by.</param>
internal sealed record WidgetSettings(string ChatwootBaseUrl, string ChatwootInboxIdentifier);
