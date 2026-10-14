namespace HubCore.Chatwoot;

/// <summary>
/// Which way a message went. Chatwoot reads it as a word on a post and gives it back as a number on a read, so both
/// live here, beside each other, and nowhere else.
/// </summary>
public enum ChatwootMessageType
{
    /// <summary>From the customer.</summary>
    Incoming = 0,

    /// <summary>To the customer, or a private note.</summary>
    Outgoing = 1,

    /// <summary>A line Chatwoot writes itself, such as "Conversation was resolved".</summary>
    Activity = 2,

    /// <summary>A template message, such as a canned WhatsApp reply.</summary>
    Template = 3,
}

internal static class ChatwootMessageTypeWire
{
    internal static string Of(ChatwootMessageType type) => type switch
    {
        ChatwootMessageType.Incoming => "incoming",
        ChatwootMessageType.Outgoing => "outgoing",
        ChatwootMessageType.Activity => "activity",
        ChatwootMessageType.Template => "template",
        _ => throw new ArgumentOutOfRangeException(nameof(type), type, null),
    };
}
