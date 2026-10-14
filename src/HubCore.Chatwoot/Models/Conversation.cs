using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace HubCore.Chatwoot.Models;

/// <summary>A conversation in the account.</summary>
public sealed class Conversation
{
    /// <summary>The conversation's display id in the account, which every route uses.</summary>
    public int Id { get; init; }

    /// <summary>The conversation's global id.</summary>
    public Guid Uuid { get; init; }

    /// <summary>The inbox the conversation is in.</summary>
    public int InboxId { get; init; }

    /// <summary>The conversation's status.</summary>
    public ConversationStatus Status { get; init; }

    /// <summary>The contact, the team, and the channel.</summary>
    public ConversationMeta? Meta { get; init; }

    /// <summary>The conversation's labels.</summary>
    public IReadOnlyList<string> Labels { get; init; } = [];

    /// <summary>The conversation's custom attributes, by key.</summary>
    public JsonObject? CustomAttributes { get; init; }

    /// <summary>When anything last happened in the conversation.</summary>
    [JsonConverter(typeof(UnixSecondsConverter))]
    public DateTimeOffset LastActivityAt { get; init; }

    /// <summary>The messages the answer carries; not the whole conversation.</summary>
    public IReadOnlyList<Message> Messages { get; init; } = [];

    /// <summary>The newest message that is not an activity line, or <see langword="null"/> when there is none.</summary>
    public Message? LastNonActivityMessage { get; init; }
}
