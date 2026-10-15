namespace HubCore.Chatwoot.Models;

/// <summary>
/// The body of a Platform user create. When a user with this email exists, Chatwoot answers with
/// that user and leaves its password as it is.
/// </summary>
public sealed class CreateUserRequest
{
    /// <summary>The user's name.</summary>
    public required string Name { get; init; }

    /// <summary>The user's email.</summary>
    public required string Email { get; init; }

    /// <summary>The user's password. Chatwoot asks for a strong one.</summary>
    public required string Password { get; init; }
}
