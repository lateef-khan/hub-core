using System.Text.Json.Nodes;

namespace HubCore.Chatwoot.Models;

/// <summary>
/// The body of a contact update. A <see langword="null"/> field is not sent, so Chatwoot keeps it.
/// Chatwoot never merges contacts: a phone number or email another contact has is refused with
/// <c>422</c>.
/// </summary>
public sealed class UpdateContactRequest
{
    /// <summary>The new name.</summary>
    public string? Name { get; init; }

    /// <summary>The new email.</summary>
    public string? Email { get; init; }

    /// <summary>The new phone number, in E.164.</summary>
    public string? PhoneNumber { get; init; }

    /// <summary>Custom attributes to set. Chatwoot keeps the contact's other custom attributes.</summary>
    public JsonObject? CustomAttributes { get; init; }
}
