namespace HubCore.Chatwoot.Models;

/// <summary>The body of a conversation create.</summary>
public sealed class CreateConversationRequest
{
    /// <summary>The contact's key in the inbox.</summary>
    public required string SourceId { get; init; }

    /// <summary>The inbox.</summary>
    public required int InboxId { get; init; }

    /// <summary>The contact.</summary>
    public int? ContactId { get; init; }

    /// <summary>The status to start in, or <see langword="null"/> for Chatwoot's choice.</summary>
    public ConversationStatus? Status { get; init; }
}
