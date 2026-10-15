using System.Text.Json.Serialization;

namespace HubCore.Frappe.Models;

/// <summary>A Frappe user.</summary>
public sealed class User
{
    /// <summary>The user's id in Frappe, which is normally its email.</summary>
    public required string Name { get; init; }

    /// <summary>The user's email.</summary>
    public string? Email { get; init; }

    /// <summary>Whether the user can sign in.</summary>
    [JsonConverter(typeof(FrappeBoolConverter))]
    public bool Enabled { get; init; }

    /// <summary>
    /// The user's Social Logins rows. A whole user, as <see cref="UsersClient.GetAsync"/> reads it, has them; the
    /// short user of <see cref="UsersClient.FindByEmailAsync"/> has none.
    /// </summary>
    public IReadOnlyList<SocialLogin> SocialLogins { get; init; } = [];
}
