namespace HubCore.Chatwoot.Models;

/// <summary>The body that adds members to an inbox. The inbox's other members stay.</summary>
public sealed class AddInboxMembersRequest
{
    /// <summary>The inbox.</summary>
    public required int InboxId { get; init; }

    /// <summary>The users to add.</summary>
    public required IReadOnlyList<int> UserIds { get; init; }
}
