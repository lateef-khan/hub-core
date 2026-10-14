using AgentCore.Application.Hooks.Notices;

using HubCore.Desk;

namespace HubCore.Calls;

/// <summary>
/// Writes an AI phone call into its Desk thread: a note when it starts, each line as it was said, and a note when it
/// ends; a call whose transfer to a person failed also gets a call back. A conversation with no Desk ids, such as a
/// call another host put on its own thread, is left alone.
/// </summary>
internal sealed class CallLines(DeskLines lines, PhoneCallback callback, PhoneLookups lookups, CallNotes notes)
{
    /// <summary>Posts the start note.</summary>
    /// <param name="notice">The fact.</param>
    /// <param name="cancellationToken">Cancels the post.</param>
    /// <returns>A task that completes once Chatwoot took the note.</returns>
    public async Task StartedAsync(CallStarted notice, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(notice);

        if (await ThreadOfAsync(notice.Scope.ConversationId, cancellationToken).ConfigureAwait(false) is ({ } thread, _))
        {
            await lines.PostNoteAsync(thread, notes.Started(notice.From), sourceId: null, cancellationToken).ConfigureAwait(false);
        }
    }

    /// <summary>Posts one line.</summary>
    /// <param name="notice">The fact.</param>
    /// <param name="cancellationToken">Cancels the post.</param>
    /// <returns>A task that completes once Chatwoot took the line.</returns>
    public async Task LineAsync(LineSpoken notice, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(notice);

        if (await ThreadOfAsync(notice.Scope.ConversationId, cancellationToken).ConfigureAwait(false) is ({ } thread, _))
        {
            await lines.PostLineAsync(thread, notice.Text, fromVisitor: notice.Speaker == Speaker.Caller, DeskChannel.Phone, cancellationToken).ConfigureAwait(false);
        }
    }

    /// <summary>Posts the end note, for a conversation a call carried.</summary>
    /// <param name="notice">The fact.</param>
    /// <param name="cancellationToken">Cancels the post.</param>
    /// <returns>A task that completes once Chatwoot took the note.</returns>
    public async Task EndedAsync(ConversationEnded notice, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(notice);

        if (notice.Call is { } call && await ThreadOfAsync(notice.Scope.ConversationId, cancellationToken).ConfigureAwait(false) is ({ } thread, _))
        {
            await lines.PostNoteAsync(thread, CallNotes.Ended(call.Seconds, notice.Reason, call.Cause), sourceId: null, cancellationToken)
                .ConfigureAwait(false);
        }
    }

    public async Task TransferFailedAsync(string conversationId, CancellationToken cancellationToken)
    {
        if (await ThreadOfAsync(conversationId, cancellationToken).ConfigureAwait(false) is ({ } thread, var caller))
        {
            await callback.QueueAsync(thread, caller, cancellationToken).ConfigureAwait(false);
        }
    }

    private async Task<(int? Thread, string? Caller)> ThreadOfAsync(string? conversationId, CancellationToken cancellationToken)
    {
        if (conversationId is null)
        {
            return (null, null);
        }

        var custom = await lookups.CustomOfAsync(conversationId, cancellationToken).ConfigureAwait(false);

        return (ChatwootIds.Read(custom)?.ConversationId, CallerNumber.Read(custom));
    }
}
