namespace HubCore.Chatwoot.Models;

/// <summary>The body of a conversation filter: conditions joined by each one's query operator.</summary>
public sealed class ConversationFilterRequest
{
    /// <summary>The conditions, in order.</summary>
    public required IReadOnlyList<FilterCondition> Payload { get; init; }
}
