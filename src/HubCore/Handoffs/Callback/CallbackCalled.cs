using HubCore.Caching;
using HubCore.Desk;
using HubCore.Handoffs.Bot;

using Microsoft.Extensions.Caching.Hybrid;
using Microsoft.Extensions.Options;

namespace HubCore.Handoffs.Callback;

/// <summary>
/// When staff dial a number a Visitor left for a call back, gives the waiting conversation to whoever dialed.
/// </summary>
internal sealed partial class CallbackCalled(
    DeskTags tags,
    DeskConversations conversations,
    DeskStaff staff,
    HybridCache cache,
    IOptions<CallbackOptions> options,
    ILogger<CallbackCalled> logger) : IPhoneCallHandler
{
    private const string Done = "done";

    /// <summary>
    /// Shared through the second level, so another server skips a call this one handled. The Phone System sends several
    /// events for one call.
    /// </summary>
    private static readonly HybridCacheEntryOptions DoneEntry = new()
    {
        Expiration = CallRingAlert.SeenFor,
        LocalCacheExpiration = CallRingAlert.SeenFor,
    };

    /// <inheritdoc />
    public async Task OnCallAsync(PhoneCall phoneCall, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(phoneCall);

        if (phoneCall.Direction != PhoneDirection.Outbound || phoneCall.OutsideNumber is not { } number)
        {
            return;
        }

        var key = $"hub:phone:calledback:{phoneCall.CallId}";

        if (await cache.PeekAsync<string>(key, cancellationToken).ConfigureAwait(false) is not null)
        {
            return;
        }

        if (await CallerAsync(phoneCall, cancellationToken).ConfigureAwait(false) is { } caller)
        {
            var waiting = await tags.FindAsync(options.Value.PhoneField, number, options.Value.Label, cancellationToken).ConfigureAwait(false);

            foreach (var conversationId in waiting)
            {
                await conversations.AssignStaffAsync(conversationId, caller.Id, cancellationToken).ConfigureAwait(false);

                LogAssigned(phoneCall.CallId, conversationId, caller.Id);
            }
        }

        await cache.SetAsync(key, Done, DoneEntry, cancellationToken: cancellationToken).ConfigureAwait(false);
    }

    private async Task<DeskStaffMember?> CallerAsync(PhoneCall call, CancellationToken cancellationToken)
    {
        foreach (var line in call.Lines)
        {
            if (await staff.FindAsync(line, cancellationToken).ConfigureAwait(false) is { } member)
            {
                return member;
            }
        }

        return null;
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "Call {CallId} dialed the call back of conversation {ConversationId}; assigned to staff {StaffId}.")]
    private partial void LogAssigned(string callId, int conversationId, int staffId);
}
