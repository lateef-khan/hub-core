namespace HubCore.Chatwoot.Models;

/// <summary>A Chatwoot user, as the Platform API shows it.</summary>
public sealed class User
{
    /// <summary>The user's id.</summary>
    public int Id { get; init; }

    /// <summary>The user's name.</summary>
    public string? Name { get; init; }

    /// <summary>The user's email.</summary>
    public string? Email { get; init; }
}
