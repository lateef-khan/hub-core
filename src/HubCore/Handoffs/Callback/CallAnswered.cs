using HubCore.Caching;
using HubCore.Desk;

using Microsoft.Extensions.Caching.Hybrid;

namespace HubCore.Handoffs.Callback;

/// <summary>
/// When a member of staff answers a call from a caller whose conversation staff hold in the Phone inbox, gives the
/// conversation to them. The assignment comes after the handoff opened the conversation, so the Desk tells the member
/// it is theirs, and it shows in their own list.
/// </summary>
internal sealed partial class CallAnswered(
    OpenPhoneConversations open,
    DeskConversations conversations,
    DeskStaff staff,
    HybridCache cache,
    ILogger<CallAnswered> logger) : IPhoneCallHandler
{
    private const string Done = "done";

    /// <summary>Shared through the second level, so another server skips a line this one handled. The Phone System sends several events for one call.</summary>
    private static readonly HybridCacheEntryOptions DoneEntry = new()
    {
        Expiration = CallRingAlert.SeenFor,
        LocalCacheExpiration = CallRingAlert.SeenFor,
    };

    /// <inheritdoc />
    public async Task OnCallAsync(PhoneCall phoneCall, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(phoneCall);

        // Staff who dial out answer nothing: the caller's own line goes straight to answered.
        if (phoneCall.Direction != PhoneDirection.Inbound || phoneCall.OutsideNumber is not { } number)
        {
            return;
        }

        var unhandled = new List<PhoneLine>();

        foreach (var line in phoneCall.Lines.Where(l => l.State == PhoneLineState.Answered))
        {
            if (await cache.PeekAsync<string>(DoneKey(phoneCall, line), cancellationToken).ConfigureAwait(false) is null)
            {
                unhandled.Add(line);
            }
        }

        // With no open conversation yet, the next event of the call looks again.
        if (unhandled.Count == 0 || await open.FindAsync(number, cancellationToken).ConfigureAwait(false) is not { } conversation)
        {
            return;
        }

        foreach (var line in unhandled)
        {
            if (await staff.FindAsync(line, cancellationToken).ConfigureAwait(false) is { } member)
            {
                await conversations.AssignStaffAsync(conversation.Id, member.Id, cancellationToken).ConfigureAwait(false);

                LogAssigned(phoneCall.CallId, conversation.Id, member.Id);
            }

            await cache.SetAsync(DoneKey(phoneCall, line), Done, DoneEntry, cancellationToken: cancellationToken).ConfigureAwait(false);
        }
    }

    private static string DoneKey(PhoneCall call, PhoneLine line) => $"hub:phone:answered:{call.CallId}:{line.LineId}";

    [LoggerMessage(Level = LogLevel.Information, Message = "Call {CallId} was answered; conversation {ConversationId} assigned to staff {StaffId}.")]
    private partial void LogAssigned(string callId, int conversationId, int staffId);
}
