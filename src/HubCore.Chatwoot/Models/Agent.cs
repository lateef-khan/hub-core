namespace HubCore.Chatwoot.Models;

/// <summary>A member of the account: an agent or an administrator.</summary>
public sealed class Agent
{
    /// <summary>The user's id.</summary>
    public int Id { get; init; }

    /// <summary>The user's name.</summary>
    public string? Name { get; init; }

    /// <summary>The user's display name when one is set, else <see cref="Name"/>.</summary>
    public string? AvailableName { get; init; }

    /// <summary>The user's email.</summary>
    public string? Email { get; init; }

    /// <summary>The user's role in the account.</summary>
    public AccountRole Role { get; init; }
}
