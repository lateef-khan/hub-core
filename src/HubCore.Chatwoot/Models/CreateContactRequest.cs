using System.Text.Json.Nodes;

namespace HubCore.Chatwoot.Models;

/// <summary>The body of a contact create.</summary>
public sealed class CreateContactRequest
{
    /// <summary>The contact's name.</summary>
    public required string Name { get; init; }

    /// <summary>The contact's email, or <see langword="null"/> for none.</summary>
    public string? Email { get; init; }

    /// <summary>The contact's phone number in E.164, or <see langword="null"/> for none.</summary>
    public string? PhoneNumber { get; init; }

    /// <summary>An inbox to give the contact a place in, or <see langword="null"/> for none.</summary>
    public int? InboxId { get; init; }

    /// <summary>Custom attributes to set, or <see langword="null"/> for none.</summary>
    public JsonObject? CustomAttributes { get; init; }
}
