namespace HubCore.Chatwoot.Models;

/// <summary>
/// The body that adds a user to the account. Chatwoot answers the same on a repeat, and sets the role
/// each time.
/// </summary>
public sealed class CreateAccountUserRequest
{
    /// <summary>The user.</summary>
    public required int UserId { get; init; }

    /// <summary>The role to give.</summary>
    public required AccountRole Role { get; init; }
}
