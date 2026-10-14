namespace HubCore.Chatwoot.Models;

/// <summary>
/// The body that takes a user out of the account. Chatwoot unassigns the user's conversations and
/// drops their inbox memberships.
/// </summary>
public sealed class DeleteAccountUserRequest
{
    /// <summary>The user.</summary>
    public required int UserId { get; init; }
}
