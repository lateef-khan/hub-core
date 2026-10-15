using System.Text.Json.Nodes;

namespace HubCore.Chatwoot.Models;

/// <summary>
/// The body that sets a conversation's custom attributes. Chatwoot replaces the whole set with this one.
/// </summary>
public sealed class UpdateCustomAttributesRequest
{
    /// <summary>Every custom attribute the conversation keeps, by key.</summary>
    public required JsonObject CustomAttributes { get; init; }
}
