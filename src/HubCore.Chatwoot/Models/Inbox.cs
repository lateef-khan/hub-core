namespace HubCore.Chatwoot.Models;

/// <summary>An inbox, as a contact's inboxes list it.</summary>
public sealed class Inbox
{
    /// <summary>The inbox's id in the account.</summary>
    public int Id { get; init; }

    /// <summary>The inbox's name.</summary>
    public string? Name { get; init; }

    /// <summary>The inbox's channel type, such as <c>Channel::Api</c>.</summary>
    public string? ChannelType { get; init; }
}
