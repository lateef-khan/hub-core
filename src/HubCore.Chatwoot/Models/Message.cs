using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace HubCore.Chatwoot.Models;

/// <summary>One message of a conversation.</summary>
public sealed class Message
{
    /// <summary>The message's id. A later message has a larger id.</summary>
    public int Id { get; init; }

    /// <summary>The words, or <see langword="null"/> for a message with only attachments.</summary>
    public string? Content { get; init; }

    /// <summary>Which way the message went.</summary>
    public MessageType MessageType { get; init; }

    /// <summary>Whether it is a private note, which only staff see.</summary>
    public bool Private { get; init; }

    /// <summary>The id the sender gave the message, or <see langword="null"/>.</summary>
    public string? SourceId { get; init; }

    /// <summary>The message's extra attributes, as Chatwoot stores them; <see langword="null"/> or empty for none.</summary>
    public JsonObject? ContentAttributes { get; init; }

    /// <summary>The conversation's display id.</summary>
    public int ConversationId { get; init; }

    /// <summary>The inbox the message is in. The Public API leaves it out.</summary>
    public int? InboxId { get; init; }

    /// <summary>When the message was made.</summary>
    [JsonConverter(typeof(UnixSecondsConverter))]
    public DateTimeOffset CreatedAt { get; init; }

    /// <summary>Who wrote it, or <see langword="null"/> for an activity line.</summary>
    public MessageSender? Sender { get; init; }
}
