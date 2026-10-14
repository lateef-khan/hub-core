using System.ComponentModel.DataAnnotations;

namespace HubCore.Chatwoot;

/// <summary>
/// Where Chatwoot is and the keys the client talks to it with.
/// </summary>
public sealed class ChatwootOptions
{
    /// <summary>The configuration section these options bind from.</summary>
    public const string SectionName = "Chatwoot";

    /// <summary>Chatwoot's address, such as <c>http://localhost:53000</c>.</summary>
    [Required, Url]
    public string BaseUrl { get; set; } = string.Empty;

    /// <summary>The Chatwoot account the inbox is in.</summary>
    [Range(1, int.MaxValue)]
    public int AccountId { get; set; }

    /// <summary>The inbox's public identifier, which its public (contact) API is addressed by.</summary>
    [Required]
    public string InboxIdentifier { get; set; } = string.Empty;

    /// <summary>The agent bot's access token, which the AI's messages are posted with.</summary>
    [Required]
    public string BotToken { get; set; } = string.Empty;

    /// <summary>
    /// The access token of a plain agent that the client reads the teams and the contact fields as,
    /// and saves a contact's phone and email with.
    /// </summary>
    public string ServiceToken { get; set; } = string.Empty;

    /// <summary>The Platform App's token: creates Desk users and asks for their one-time sign-in links.</summary>
    public string PlatformToken { get; set; } = string.Empty;

    /// <summary>An administrator's token.</summary>
    public string AdminToken { get; set; } = string.Empty;

    /// <summary>The inbox's numeric id, which inbox members are added to.</summary>
    public int InboxId { get; set; }
}
