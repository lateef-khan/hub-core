namespace HubCore.Chatwoot.Models;

/// <summary>The body of an assignment: an agent, a team, or both.</summary>
public sealed class AssignConversationRequest
{
    /// <summary>The agent's user id, or <see langword="null"/> to leave the agent as it is.</summary>
    public int? AssigneeId { get; init; }

    /// <summary>The team's id, or <see langword="null"/> to leave the team as it is.</summary>
    public int? TeamId { get; init; }
}
