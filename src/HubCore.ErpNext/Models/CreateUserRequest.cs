namespace HubCore.ErpNext.Models;

/// <summary>The body that makes an ERPNext user.</summary>
public sealed class CreateUserRequest
{
    /// <summary>The user's email, which becomes its id (lowercased).</summary>
    public required string Email { get; init; }

    /// <summary>The user's first name.</summary>
    public required string FirstName { get; init; }

    /// <summary>The user's last name, or an empty string.</summary>
    public required string LastName { get; init; }

    /// <summary>
    /// The roles to give the user, by name. With none that allows the desk, ERPNext saves the user as a Website User,
    /// who cannot open the desk; with one, as a System User. ERPNext drops the roles, and still makes the user, when
    /// the API user has no right to change roles.
    /// </summary>
    public IReadOnlyList<string> Roles { get; init; } = [];

    /// <summary>Whether ERPNext emails the user a welcome mail: 0 for no, 1 for yes.</summary>
    public int SendWelcomeEmail { get; init; }
}
