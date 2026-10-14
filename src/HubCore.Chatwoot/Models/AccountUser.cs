namespace HubCore.Chatwoot.Models;

/// <summary>A user's membership of an account.</summary>
public sealed class AccountUser
{
    /// <summary>The membership's id.</summary>
    public int Id { get; init; }

    /// <summary>The account.</summary>
    public int AccountId { get; init; }

    /// <summary>The user.</summary>
    public int UserId { get; init; }

    /// <summary>The user's role in the account.</summary>
    public AccountRole Role { get; init; }
}
