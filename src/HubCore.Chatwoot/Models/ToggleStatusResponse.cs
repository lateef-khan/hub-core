namespace HubCore.Chatwoot.Models;

/// <summary>What a status change answers.</summary>
public sealed class ToggleStatusResponse
{
    /// <summary>Whether Chatwoot changed it; null when a bot hands the conversation to staff.</summary>
    public bool? Success { get; init; }

    /// <summary>The conversation's display id.</summary>
    public int ConversationId { get; init; }

    /// <summary>The status it has now.</summary>
    public ConversationStatus CurrentStatus { get; init; }
}
