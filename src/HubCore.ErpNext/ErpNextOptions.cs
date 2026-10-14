using System.ComponentModel.DataAnnotations;

namespace HubCore.ErpNext;

/// <summary>
/// Where ERPNext is, the API key <see cref="ErpNextClient"/> calls its REST API with, and the secret it signs
/// sign-in notes with.
/// </summary>
public sealed class ErpNextOptions : IValidatableObject
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "ErpNext";

    /// <summary>ERPNext's address as the server reaches it, such as <c>https://erp.example.com</c>.</summary>
    [Required, Url]
    public string BaseUrl { get; set; } = string.Empty;

    /// <summary>
    /// ERPNext's address as a browser reaches it, which the sign-in links start with. When empty,
    /// <see cref="BaseUrl"/> is used.
    /// </summary>
    public string? PublicUrl { get; set; }

    /// <summary>The API key of the ERPNext user the calls are made as.</summary>
    [Required]
    public string ApiKey { get; set; } = string.Empty;

    /// <summary>The API secret that goes with <see cref="ApiKey"/>.</summary>
    [Required]
    public string ApiSecret { get; set; } = string.Empty;

    /// <summary>The secret the <c>hub_sign_in</c> Frappe app checks sign-in notes with.</summary>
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
