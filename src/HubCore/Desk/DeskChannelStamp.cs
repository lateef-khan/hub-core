using System.Text.Json.Nodes;

namespace HubCore.Desk;

/// <summary>The <c>channel</c> attribute every line of a Desk thread carries, so a catch-up knows where it was said.</summary>
internal static class DeskChannelStamp
{
    /// <summary>The content attribute that holds the stamp.</summary>
    public const string Attribute = "channel";

    /// <summary>The word a channel is stamped with.</summary>
    public static string Of(DeskChannel channel) => channel switch
    {
        DeskChannel.Web => "web",
        DeskChannel.Phone => "phone",
        _ => throw new ArgumentOutOfRangeException(nameof(channel), channel, null),
    };

    /// <summary>
    /// Reads a message's channel. Built from <see cref="Of"/>, so a new channel is one edit there. A stamp no channel
    /// has, such as one a newer Hub wrote, reads as the web chat's, as a message with no stamp does.
    /// </summary>
    public static DeskChannel Read(JsonObject? contentAttributes)
        => Enum.GetValues<DeskChannel>().FirstOrDefault(
            channel => contentAttributes?[Attribute] is JsonValue stamp
                && stamp.TryGetValue<string>(out var word)
                && Of(channel) == word,
            DeskChannel.Web);
}
