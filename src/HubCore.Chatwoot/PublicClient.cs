namespace HubCore.Chatwoot;

/// <summary>
/// Chatwoot's Public (client) API: what an inbox's contacts see. It sends no token; each call names
/// the inbox by its public identifier.
/// </summary>
public sealed class PublicClient
{
    internal PublicClient(ChatwootConnection connection)
    {
        Inboxes = new PublicInboxesClient(connection);
        Contacts = new PublicContactsClient(connection);
        Messages = new PublicMessagesClient(connection);
    }

    /// <summary>Inboxes.</summary>
    public PublicInboxesClient Inboxes { get; }

    /// <summary>An inbox's contacts.</summary>
    public PublicContactsClient Contacts { get; }

    /// <summary>A contact's messages.</summary>
    public PublicMessagesClient Messages { get; }

    internal static string InboxRoute(string inboxIdentifier)
    {
        ArgumentException.ThrowIfNullOrEmpty(inboxIdentifier);

        return $"inboxes/{Uri.EscapeDataString(inboxIdentifier)}";
    }

    internal static string ContactRoute(string inboxIdentifier, string contactIdentifier)
    {
        ArgumentException.ThrowIfNullOrEmpty(contactIdentifier);

        return $"{InboxRoute(inboxIdentifier)}/contacts/{Uri.EscapeDataString(contactIdentifier)}";
    }
}
