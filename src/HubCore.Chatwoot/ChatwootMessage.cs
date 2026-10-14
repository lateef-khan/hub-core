using System.Text.Json;

namespace HubCore.Chatwoot;

/// <summary>One message of a conversation, as either side of Chatwoot lists it.</summary>
/// <param name="Id">The message's id. A later message has a larger id.</param>
/// <param name="Content">The words, or <see langword="null"/> for a message with only attachments.</param>
/// <param name="MessageType">Which way the message went.</param>
/// <param name="Sender">Who wrote it.</param>
/// <param name="SenderName">
/// The sender's name. A member of staff goes by <see cref="ChatwootStaffName"/>, as the visitor sees them.
/// </param>
/// <param name="Channel">Where it was said.</param>
public sealed record ChatwootMessage(
    int Id, string? Content, ChatwootMessageType MessageType, ChatwootSender Sender, string? SenderName, ChatwootChannel Channel = ChatwootChannel.Web)
{
    /// <summary>A private note, which only staff see. The visitor's side never lists one.</summary>
    public bool Private { get; init; }

    internal static ChatwootMessage Read(JsonElement message)
    {
        var sender = message.TryGetProperty("sender", out var s) && s.ValueKind == JsonValueKind.Object ? s : (JsonElement?)null;
        var from = SenderOf(sender?.GetProperty("type").GetString());

        return new ChatwootMessage(
            message.GetProperty("id").GetInt32(),
            message.GetProperty("content").GetString(),
            (ChatwootMessageType)message.GetProperty("message_type").GetInt32(),
            from,
            sender is { } who ? NameOf(who, from) : null,
            ChatwootChannelStamp.Read(StampOf(message)))
        {
            Private = message.TryGetProperty("private", out var isPrivate) && isPrivate.ValueKind == JsonValueKind.True,
        };
    }

    private static ChatwootSender SenderOf(string? type) => type switch
    {
        "contact" => ChatwootSender.Customer,
        "user" => ChatwootSender.Staff,
        "agent_bot" => ChatwootSender.Bot,
        _ => ChatwootSender.None,
    };

    private static string? StampOf(JsonElement message)
        => message.TryGetProperty("content_attributes", out var attributes)
            && attributes.ValueKind == JsonValueKind.Object
            && attributes.TryGetProperty(ChatwootChannelStamp.Attribute, out var stamp)
            && stamp.ValueKind == JsonValueKind.String
                ? stamp.GetString()
                : null;

    /// <summary>A member of staff by <see cref="ChatwootStaffName"/>; anyone else by their name.</summary>
    private static string? NameOf(JsonElement sender, ChatwootSender from)
    {
        var name = sender.GetProperty("name").GetString();

        return from == ChatwootSender.Staff
            ? ChatwootStaffName.Of(name, sender.TryGetProperty("available_name", out var available) ? available.GetString() : null)
            : name;
    }
}
