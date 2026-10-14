namespace HubCore.Chatwoot.Models;

/// <summary>A contact's place in one inbox.</summary>
public sealed class ContactInbox
{
    /// <summary>The contact's key in the inbox, which the Public API addresses the contact by.</summary>
    public string? SourceId { get; init; }

    /// <summary>The inbox.</summary>
    public Inbox? Inbox { get; init; }
}
