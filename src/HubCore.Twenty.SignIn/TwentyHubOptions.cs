using System.ComponentModel.DataAnnotations;

namespace HubCore.Twenty.SignIn;

/// <summary>
/// Where the CRM is and the secret <see cref="TwentyHubClient"/> calls its sign-in add-on with.
/// </summary>
public sealed class TwentyHubOptions
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "Twenty";

    /// <summary>The CRM's address as the server reaches it, such as <c>https://crm.example.com</c>.</summary>
    [Required, Url]
    public string BaseUrl { get; set; } = string.Empty;

    /// <summary>The secret the add-on checks bearer calls with.</summary>
    [Required]
    public string HubSecret { get; set; } = string.Empty;
}
