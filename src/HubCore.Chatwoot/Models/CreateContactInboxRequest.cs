namespace HubCore.Chatwoot.Models;

/// <summary>The body that gives a contact a place in an inbox.</summary>
public sealed class CreateContactInboxRequest
{
    /// <summary>The inbox's id.</summary>
    public required int InboxId { get; init; }

    /// <summary>The contact's key in the inbox, or <see langword="null"/> to let Chatwoot make one.</summary>
    public string? SourceId { get; init; }
}
