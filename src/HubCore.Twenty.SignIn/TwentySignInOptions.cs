using System.ComponentModel.DataAnnotations;

namespace HubCore.Twenty.SignIn;

/// <summary>
/// Where the CRM is and the secret the CRM's sign-in add-on checks calls and sign-in notes with.
/// </summary>
public sealed class TwentySignInOptions
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "Twenty";

    /// <summary>
    /// The CRM's address. The same address builds the browser's sign-in link, so it must be one the
    /// browser reaches too.
    /// </summary>
    [Required, Url]
    public string BaseUrl { get; set; } = string.Empty;

    /// <summary>The secret the add-on checks notes and user creates with.</summary>
    [Required]
    public string HubSecret { get; set; } = string.Empty;
}
