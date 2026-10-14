using HubCore.Chatwoot.Models;

namespace HubCore.Desk;

/// <summary>One message of a Desk thread, as the Hub reads it.</summary>
/// <param name="Id">The message's id. A later message has a larger id.</param>
/// <param name="Content">The words, or <see langword="null"/> for a message with only attachments.</param>
/// <param name="Sender">Who wrote it.</param>
/// <param name="SenderName">The sender's name. A member of staff goes by <see cref="StaffName"/>, as the Visitor sees them.</param>
/// <param name="Channel">Where it was said.</param>
internal sealed record DeskMessage(int Id, string? Content, DeskSender Sender, string? SenderName, DeskChannel Channel)
{
    /// <summary>Reads a message the Desk listed.</summary>
    public static DeskMessage Of(Message message)
    {
        ArgumentNullException.ThrowIfNull(message);

        var sender = SenderOf(message.Sender?.Type);

        return new DeskMessage(
            message.Id,
            message.Content,
            sender,
            message.Sender is { } who ? NameOf(who, sender) : null,
            DeskChannelStamp.Read(message.ContentAttributes));
    }

    private static DeskSender SenderOf(string? type) => type switch
    {
        "contact" => DeskSender.Visitor,
        "user" => DeskSender.Staff,
        "agent_bot" => DeskSender.Bot,
        _ => DeskSender.None,
    };

    private static string? NameOf(MessageSender sender, DeskSender from)
        => from == DeskSender.Staff ? StaffName.Of(sender.Name, sender.AvailableName) : sender.Name;
}
