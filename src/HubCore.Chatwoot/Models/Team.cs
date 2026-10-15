namespace HubCore.Chatwoot.Models;

/// <summary>A team in the account.</summary>
public sealed class Team
{
    /// <summary>The team's id.</summary>
    public int Id { get; init; }

    /// <summary>The team's name.</summary>
    public string? Name { get; init; }

    /// <summary>The team's description.</summary>
    public string? Description { get; init; }
}
