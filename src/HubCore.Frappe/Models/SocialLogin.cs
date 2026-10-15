using System.Text.Json.Serialization;

namespace HubCore.Frappe.Models;

/// <summary>
/// A row of the user's Social Logins table: a sign-in provider that knows the user. Frappe adds a <c>frappe</c> row
/// to every user it makes. A row of any other provider with a user id marks the user as one who signs in through
/// single sign-on, which Frappe CRM reads to skip asking a user with no password to set one.
/// </summary>
public sealed class SocialLogin
{
    /// <summary>The provider's name, such as <c>frappe</c> or <c>hub</c>. Frappe does not check it against its Social Login Keys.</summary>
    public required string Provider { get; init; }

    /// <summary>The user's id at the provider.</summary>
    [JsonPropertyName("userid")]
    public string? UserId { get; init; }

    /// <summary>The user's name at the provider, if it has one.</summary>
    [JsonIgnore(Condition = JsonIgnoreCondition.WhenWritingNull)]
    public string? Username { get; init; }
}
