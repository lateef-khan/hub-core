using AgentCore.Application.Conversation.Commands;

using HubCore.Handoffs.Bot;

using Microsoft.Extensions.Options;

namespace HubCore.Calls;

internal sealed class TransferToStaffTool(BusinessHoursTool hours, IOptions<PhoneTransferOptions> options)
{
    public const string Connecting =
        "The caller is put through to a person right after your answer. Tell them in one short sentence that you are connecting them now.";

    public const string OfferCallBack =
        "A person cannot be put on this call. Offer a call back instead: follow the handoff skill.";

    /// <summary>The call back is queued by then and the call goes on. The voice keeps this for the rest of the call, so it names one event that is over.</summary>
    public const string TransferFailed =
        "The transfer to staff you just started did not go through. Say so once, say a note was left for the team and someone will call the caller back, then ask if there is anything else you can help with.";

    public const string AlreadyEnding = "The call is already ending. Answer with one short goodbye.";

    public async Task<string> AskAsync(string? department, IChannelControl channel, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(channel);

        if (options.Value.LineFor(department) is not { } line)
        {
            return OfferCallBack;
        }

        // Nobody answers a transferred call while the office is closed, and a call that rings out is a failed transfer.
        var office = await hours.ReadAsync(cancellationToken).ConfigureAwait(false);
        
        if (!office.Open)
        {
            return $"The office is closed now; it opens {office.NextOpening ?? "on the next working day"}. {OfferCallBack}";
        }

        return channel.Send(new TransferCommand(line) { IfFailed = TransferFailed }) switch
        {
            ChannelCommandResult.Scheduled => Connecting,
            ChannelCommandResult.Ending => AlreadyEnding,
            _ => OfferCallBack,
        };
    }
}
