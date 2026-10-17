using System.ComponentModel.DataAnnotations;

namespace HubCore.Frappe;

/// <summary>
/// Where the Frappe site is, and the API key <see cref="FrappeClient"/> calls its REST API with.
/// </summary>
public sealed class FrappeOptions
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "Frappe";

    /// <summary>The Frappe site's address as the server reaches it, such as <c>https://erp.example.com</c>.</summary>
    [Required, Url]
    public string BaseUrl { get; set; } = string.Empty;

    /// <summary>The API key of the Frappe user the calls are made as.</summary>
    [Required]
    public string ApiKey { get; set; } = string.Empty;

    /// <summary>The API secret that goes with <see cref="ApiKey"/>.</summary>
    [Required]
    public string ApiSecret { get; set; } = string.Empty;

    /// <summary>
    /// The roles a Frappe user gets when the Hub makes it, such as <c>Sales User</c>. An adopted user keeps the
    /// roles it has. With no role that allows the desk, Frappe saves the new user as a Website User, who cannot open
    /// the desk until an administrator adds one. The API user must have the right to change a user's roles (level 1 on
    /// User): without it, Frappe makes the user with no roles and says nothing.
    /// </summary>
    public List<string> NewUserRoles { get; set; } = [];
}
