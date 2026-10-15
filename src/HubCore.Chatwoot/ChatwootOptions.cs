using System.ComponentModel.DataAnnotations;

namespace HubCore.Chatwoot;

/// <summary>
/// Where Chatwoot is and the credentials <see cref="ChatwootClient"/> sends.
/// </summary>
public sealed class ChatwootOptions : IValidatableObject
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "Chatwoot";

    /// <summary>Chatwoot's address, such as <c>https://chatwoot.example.com</c>.</summary>
    [Required, Url]
    public string BaseUrl { get; set; } = string.Empty;

    /// <summary>The account every Application and Platform API call is made in.</summary>
    [Range(1, int.MaxValue)]
    public int AccountId { get; set; }

    /// <summary>
    /// The access token sent on every Application API call: a user's or an agent bot's
    /// <c>api_access_token</c>. Needed only for the Application API groups; an Application call
    /// without it throws <see cref="InvalidOperationException"/>.
    /// </summary>
    public string ApiAccessToken { get; set; } = string.Empty;

    /// <summary>
    /// The Platform App's access token. Needed only for <see cref="ChatwootClient.Platform"/>; a
    /// Platform call without it throws <see cref="InvalidOperationException"/>.
    /// </summary>
    public string? PlatformToken { get; set; }

    IEnumerable<ValidationResult> IValidatableObject.Validate(ValidationContext validationContext)
    {
        if (string.IsNullOrWhiteSpace(ApiAccessToken) && string.IsNullOrWhiteSpace(PlatformToken))
        {
            yield return new ValidationResult(
                $"Set {nameof(ApiAccessToken)}, {nameof(PlatformToken)}, or both.", [nameof(ApiAccessToken), nameof(PlatformToken)]);
        }
    }
}
