namespace HubCore.ErpNext.Models;

/// <summary>The body that makes an ERPNext user. It has no roles; an administrator gives them in ERPNext.</summary>
public sealed class CreateUserRequest
{
    /// <summary>The user's email, which becomes its id.</summary>
    public required string Email { get; init; }

    /// <summary>The user's first name.</summary>
    public required string FirstName { get; init; }

    /// <summary>The user's last name, or an empty string.</summary>
    public required string LastName { get; init; }

    /// <summary>The kind of user. A System User can open the desk app.</summary>
    public string UserType { get; init; } = "System User";

    /// <summary>Whether ERPNext emails the user a welcome mail: 0 for no, 1 for yes.</summary>
    public int SendWelcomeEmail { get; init; }
}
