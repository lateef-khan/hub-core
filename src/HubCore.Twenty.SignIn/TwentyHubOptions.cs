using System.ComponentModel.DataAnnotations;

namespace HubCore.Twenty.SignIn;

/// <summary>
/// Where the CRM is and the secret <see cref="TwentyHubClient"/> calls its sign-in add-on with.
/// </summary>
public sealed class TwentyHubOptions : IValidatableObject
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "Twenty";

    /// <summary>The CRM's address as the server reaches it, such as <c>https://crm.example.com</c>.</summary>
    [Required, Url]
    public string BaseUrl { get; set; } = string.Empty;

    /// <summary>
    /// The CRM's address as a browser reaches it, which the sign-in links start with. When empty,
    /// <see cref="BaseUrl"/> is used.
    /// </summary>
    public string? PublicUrl { get; set; }

    /// <summary>The secret the add-on checks bearer calls and sign-in notes with.</summary>
    [Required]
    public string HubSecret { get; set; } = string.Empty;

    IEnumerable<ValidationResult> IValidatableObject.Validate(ValidationContext validationContext)
    {
        // An empty value is valid (an unset environment variable binds as empty), so [Url] cannot be used.
        if (!string.IsNullOrWhiteSpace(PublicUrl)
            && !(Uri.TryCreate(PublicUrl, UriKind.Absolute, out var uri) && uri.Scheme is "http" or "https"))
        {
            yield return new ValidationResult("PublicUrl must be empty or an http or https address.", [nameof(PublicUrl)]);
        }
    }
}
