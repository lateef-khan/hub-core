namespace HubCore.Chatwoot;

/// <summary>Where a message in a Chatwoot thread was said.</summary>
public enum ChatwootChannel
{
    /// <summary>The web chat. A message with no stamp, such as one typed in the widget, is the web chat's.</summary>
    Web,

    /// <summary>The phone line.</summary>
    Phone,
}

internal static class ChatwootChannelStamp
{
    internal const string Attribute = "channel";

    internal static string Of(ChatwootChannel channel) => channel switch
    {
        ChatwootChannel.Web => "web",
        ChatwootChannel.Phone => "phone",
        _ => throw new ArgumentOutOfRangeException(nameof(channel), channel, null),
    };

    // Built from Of, so a new channel is one edit here. A stamp no channel has, such as one a newer version wrote, reads
    // as the web chat's, as a message with no stamp does.
    internal static ChatwootChannel Read(string? stamp)
        => Enum.GetValues<ChatwootChannel>().FirstOrDefault(channel => Of(channel) == stamp, ChatwootChannel.Web);
}
