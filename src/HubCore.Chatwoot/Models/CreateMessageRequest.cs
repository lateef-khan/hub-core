using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace HubCore.Chatwoot.Models;

/// <summary>The body of a message create.</summary>
public sealed class CreateMessageRequest
{
    /// <summary>The words.</summary>
    public required string Content { get; init; }

    /// <summary>
    /// Which way the message goes. On an API inbox, <see cref="MessageType.Incoming"/> files it as the contact's.
    /// </summary>
    [JsonConverter(typeof(JsonStringEnumConverter<MessageType>))]
    public MessageType MessageType { get; init; } = MessageType.Outgoing;

    /// <summary>Whether it is a private note, which only staff see.</summary>
    public bool Private { get; init; }

    /// <summary>An id to find the message by later, or <see langword="null"/> for none.</summary>
    public string? SourceId { get; init; }

    /// <summary>Extra attributes to store on the message, or <see langword="null"/> for none.</summary>
    public JsonObject? ContentAttributes { get; init; }
}
