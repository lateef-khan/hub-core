namespace HubCore.Twenty.SignIn.Models;

/// <summary>The body that makes a CRM user.</summary>
public sealed class CreateUserRequest
{
    /// <summary>The user's email. A CRM user that already has it is adopted.</summary>
    public required string Email { get; init; }

    /// <summary>The user's first name.</summary>
    public required string FirstName { get; init; }

    /// <summary>The user's last name, or an empty string.</summary>
    public required string LastName { get; init; }
}
