using System.ComponentModel.DataAnnotations;
using System.Text;

namespace HubCore.Frappe;

/// <summary>
/// Where the Frappe site is, the API key <see cref="FrappeClient"/> calls its REST API with, and the secret it signs
/// sign-in notes with.
/// </summary>
public sealed class FrappeOptions : IValidatableObject
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "Frappe";

    /// <summary>The Frappe site's address as the server reaches it, such as <c>https://erp.example.com</c>.</summary>
    [Required, Url]
    public string BaseUrl { get; set; } = string.Empty;

    /// <summary>
    /// The Frappe site's address as a browser reaches it, which the sign-in links start with. When empty,
    /// <see cref="BaseUrl"/> is used.
    /// </summary>
    public string? PublicUrl { get; set; }

    /// <summary>The API key of the Frappe user the calls are made as.</summary>
    [Required]
    public string ApiKey { get; set; } = string.Empty;

    /// <summary>The API secret that goes with <see cref="ApiKey"/>.</summary>
    [Required]
    public string ApiSecret { get; set; } = string.Empty;

    /// <summary>
    /// The secret the <c>hub_sign_in</c> Frappe app checks sign-in notes with. It must be at least
    /// <see cref="MinimumHubSecretBytes"/> bytes as UTF-8: the Frappe app refuses a shorter one.
    /// </summary>
    [Required]
    public string HubSecret { get; set; } = string.Empty;

    /// <summary>
    /// The roles a Frappe user gets when the Hub makes it, such as <c>Sales User</c>. An adopted user keeps the
    /// roles it has. With no role that allows the desk, Frappe saves the new user as a Website User, who cannot open
    /// the desk until an administrator adds one. The API user must have the right to change a user's roles (level 1 on
    /// User): without it, Frappe makes the user with no roles and says nothing.
    /// </summary>
    public List<string> NewUserRoles { get; set; } = [];

    /// <summary>The shortest <see cref="HubSecret"/> the Frappe app accepts, in UTF-8 bytes.</summary>
    public const int MinimumHubSecretBytes = 32;

    /// <summary>
    /// The Frappe site's address as a browser reaches it, without a trailing slash: <see cref="PublicUrl"/>, or
    /// <see cref="BaseUrl"/> when that is empty.
    /// </summary>
    public string BrowserUrl => (string.IsNullOrWhiteSpace(PublicUrl) ? BaseUrl : PublicUrl).TrimEnd('/');

    IEnumerable<ValidationResult> IValidatableObject.Validate(ValidationContext validationContext)
    {
        // An empty value is valid (an unset environment variable binds as empty), so [Url] cannot be used.
        if (!string.IsNullOrWhiteSpace(PublicUrl)
            && !(Uri.TryCreate(PublicUrl, UriKind.Absolute, out var uri) && uri.Scheme is "http" or "https"))
        {
            yield return new ValidationResult("PublicUrl must be empty or an http or https address.", [nameof(PublicUrl)]);
        }

        if (HubSecret.Length > 0 && Encoding.UTF8.GetByteCount(HubSecret) < MinimumHubSecretBytes)
        {
            yield return new ValidationResult(
                $"HubSecret must be at least {MinimumHubSecretBytes} bytes: the hub_sign_in Frappe app refuses a shorter secret.",
                [nameof(HubSecret)]);
        }
    }
}
