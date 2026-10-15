using AgentCore.Application.Conversation.Commands;

using HubCore.Desk;
using HubCore.Handoffs.Bot;

using Microsoft.Extensions.Options;

namespace HubCore.Calls;

/// <summary>
/// Puts the phone call of the turn under way through to staff. The transfer is scheduled first; only when it is, the
/// summary goes into the call's Desk conversation and the conversation is opened for staff, before the model's answer
/// ends the turn and the call is transferred. When the call cannot be put through, nothing is written and nothing is
/// kept for a call back: the caller is asked to call again in office hours.
/// </summary>
internal sealed partial class TransferToStaffTool(
    BusinessHoursTool hours,
    IOptions<PhoneTransferOptions> options,
    PhoneLookups lookups,
    DeskConversations conversations,
    DeskLines lines,
    DeskTeams teams,
    ILogger<TransferToStaffTool> logger)
{
    public const string Connecting =
        "The caller is put through to a person right after your answer. Tell them in one short sentence that you are connecting them now.";

    public const string CallAgain =
        "A person cannot be put on this call. Tell the caller you cannot connect them now, and ask them to call again in office hours.";

    /// <summary>The call goes on by then. The voice keeps this for the rest of the call, so it names one event that is over.</summary>
    public const string TransferFailed =
        "The transfer to staff you just started did not go through. Say so once, ask the caller to call again in office hours, then ask if there is anything else you can help with.";

    public const string AlreadyEnding = "The call is already ending. Answer with one short goodbye.";

    public async Task<string> AskAsync(
        string conversationId, string? department, string? summary, IChannelControl channel, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(channel);

        if (options.Value.LineFor(department) is not { } line)
        {
            return CallAgain;
        }

        // Nobody answers a transferred call while the office is closed, and a call that rings out is a failed transfer.
        var office = await hours.ReadAsync(cancellationToken).ConfigureAwait(false);

        if (!office.Open)
        {
            return $"The office is closed now; it opens {office.NextOpening ?? "on the next working day"}. Tell the caller, and ask them to call again then.";
        }

        switch (channel.Send(new TransferCommand(line) { IfFailed = TransferFailed }))
        {
            case ChannelCommandResult.Scheduled:
                await HandToStaffAsync(conversationId, options.Value.DepartmentFor(department), summary, cancellationToken).ConfigureAwait(false);
                return Connecting;
            case ChannelCommandResult.Ending:
                return AlreadyEnding;
            default:
                return CallAgain;
        }
    }

    /// <summary>
    /// Leaves the summary for staff, sets the team, and opens the call's conversation, in that order: the note first,
    /// while the conversation is still the AI's and nobody is told, then the open, which tells staff and lets the ring
    /// note find the conversation. A step Chatwoot refuses is skipped: the transfer is already under way.
    /// </summary>
    private async Task HandToStaffAsync(string conversationId, string department, string? summary, CancellationToken cancellationToken)
    {
        if (ChatwootIds.Read(await lookups.CustomOfAsync(conversationId, cancellationToken).ConfigureAwait(false)) is not { } ids)
        {
            return;
        }

        var thread = ids.ConversationId;

        await TryAsync("posting the note", () => lines.PostNoteAsync(thread, HandoffNote.ForPhone(department, summary ?? string.Empty), sourceId: null, cancellationToken))
            .ConfigureAwait(false);

        await TryAsync(
            "setting the team",
            async () =>
            {
                var team = (await teams.ListAsync(cancellationToken).ConfigureAwait(false))
                    .FirstOrDefault(t => string.Equals(t.Name, department, StringComparison.OrdinalIgnoreCase));

                if (team is not null)
                {
                    await conversations.AssignTeamAsync(thread, team.Id, cancellationToken).ConfigureAwait(false);
                }
            }).ConfigureAwait(false);

        await TryAsync("opening the conversation", () => conversations.HandToStaffAsync(thread, cancellationToken)).ConfigureAwait(false);
    }

    private async Task TryAsync(string step, Func<Task> work)
    {
        try
        {
            await work().ConfigureAwait(false);
        }
        catch (HttpRequestException failure)
        {
            LogStepSkipped(failure, step);
        }
    }

    [LoggerMessage(Level = LogLevel.Warning, Message = "The transfer to staff went on without {Step}.")]
    private partial void LogStepSkipped(Exception failure, string step);
}
