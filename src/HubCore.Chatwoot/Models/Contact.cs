using System.Text.Json.Nodes;

namespace HubCore.Chatwoot.Models;

/// <summary>A contact in the account.</summary>
public sealed class Contact
{
    /// <summary>The contact's id in the account.</summary>
    public int Id { get; init; }

    /// <summary>The contact's name.</summary>
    public string? Name { get; init; }

    /// <summary>The contact's email.</summary>
    public string? Email { get; init; }

    /// <summary>The contact's phone number, in E.164.</summary>
    public string? PhoneNumber { get; init; }

    /// <summary>The contact's custom attributes, by key.</summary>
    public JsonObject? CustomAttributes { get; init; }

    /// <summary>The contact's place in each inbox it is in. Not every answer lists them.</summary>
    public IReadOnlyList<ContactInbox> ContactInboxes { get; init; } = [];
}
