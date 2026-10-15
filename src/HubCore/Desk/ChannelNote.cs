using System.Text;

using Microsoft.Extensions.AI;

namespace HubCore.Desk;

/// <summary>
/// A stretch of the conversation the customer had on another channel, such as a phone call, as one system message
/// for the AI. It has the shape of <see cref="StaffPhaseNote"/>, for the same reason: lines the AI did not write must
/// sit on neither side of the chat, or it reads another channel's answers as its own.
/// </summary>
internal static class ChannelNote
{
    public const string Closing =
        "What was said or promised there, the company said and promised. Do not deny it or change it.";

    /// <param name="channel">The channel the stretch was had on.</param>
    /// <param name="stretch">The stretch, oldest first: the customer's lines and the other channel's answers.</param>
    public static ChatMessage For(DeskChannel channel, IEnumerable<DeskMessage> stretch)
    {
        ArgumentNullException.ThrowIfNull(stretch);

        var (opening, customer, answerer) = Caption(channel);
        var text = new StringBuilder(opening).Append('\n');

        foreach (var message in stretch)
        {
            text.Append(message.Sender == DeskSender.Visitor ? customer : answerer).Append(": ").Append(message.Content).Append('\n');
        }

        return new ChatMessage(ChatRole.System, text.Append(Closing).ToString());
    }

    private static (string Opening, string Customer, string Answerer) Caption(DeskChannel channel) => channel switch
    {
        DeskChannel.Web => (
            "While you were away, the customer wrote to us in the web chat. You did not write these lines.",
            "Customer",
            "Web chat assistant"),
        DeskChannel.Phone => (
            "While you were away, the customer phoned in and spoke with our phone assistant. You did not write these lines.",
            "Caller",
            "Phone assistant"),
        _ => throw new ArgumentOutOfRangeException(nameof(channel), channel, null),
    };
}
