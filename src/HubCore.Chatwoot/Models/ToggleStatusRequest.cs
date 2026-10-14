namespace HubCore.Chatwoot.Models;

/// <summary>The body of a status change.</summary>
public sealed class ToggleStatusRequest
{
    /// <summary>The new status.</summary>
    public required ConversationStatus Status { get; init; }
}
