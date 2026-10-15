namespace HubCore.Chatwoot.Models;

/// <summary>A contact, as the inbox's Public API shows it to the contact itself.</summary>
public sealed class PublicContact
{
    /// <summary>The contact's id in the account.</summary>
    public int Id { get; init; }

    /// <summary>The contact's key in the inbox.</summary>
    public string? SourceId { get; init; }

    /// <summary>The token the contact's live updates are sent on.</summary>
    public string? PubsubToken { get; init; }

    /// <summary>The contact's name.</summary>
    public string? Name { get; init; }

    /// <summary>The contact's email.</summary>
    public string? Email { get; init; }

    /// <summary>The contact's phone number, in E.164.</summary>
    public string? PhoneNumber { get; init; }
}
