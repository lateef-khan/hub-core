using AgentCore.Application.Ports;

using HubCore.Desk;
using HubCore.Handoffs.Bot;
using HubCore.Handoffs.Model;

using Microsoft.Extensions.Options;

namespace HubCore.Calls;

/// <summary>
/// Finds the Desk thread a phone call belongs to, and opens the call's AgentCore conversation on it. A caller is
/// the same person as the Visitor whose thread waits for a call back from this number, else the contact staff saved
/// with this number, else someone new.
/// </summary>
internal sealed class PhoneThreads(
    DeskPhoneContacts contacts,
    DeskConversations threads,
    DeskNotes notes,
    DeskTags tags,
    VisitorPhone visitorPhone,
    IOptions<CallbackOptions> callback,
    IConversations conversations)
{
    /// <summary>The name of a contact made for a caller whose number did not come through.</summary>
    public const string UnknownCaller = "Unknown caller";

    /// <summary>Names the conversation a call runs on, before its Desk thread is known.</summary>
    /// <param name="callId">The phone vendor's id for the call.</param>
    /// <returns><c>call_{callId}</c>: its own id per call, so a call never collides with a web chat on the same thread.</returns>
    public static string ConversationIdOf(string callId)
    {
        ArgumentException.ThrowIfNullOrEmpty(callId);

        return "call_" + callId;
    }

    /// <summary>Puts the call's conversation on the caller's Desk thread.</summary>
    /// <param name="conversationId">The call's conversation, from <see cref="ConversationIdOf"/>.</param>
    /// <param name="from">The caller's number, as the phone vendor gave it, or <see langword="null"/>.</param>
    /// <param name="cancellationToken">Cancels the lookups.</param>
    /// <returns>A note from the thread's earlier handoff, or <see langword="null"/> when there is none.</returns>
    public async Task<string?> OpenAsync(string conversationId, string? from, CancellationToken cancellationToken)
    {
        ArgumentException.ThrowIfNullOrEmpty(conversationId);

        var caller = visitorPhone.TryRead(from, out var e164) ? e164 : null;

        var (threadId, sourceId, brief) = await FindThreadAsync(caller, cancellationToken).ConfigureAwait(false);

        // The tools address the caller by the contact's inbox key, as they address a web Visitor.
        if (sourceId is null)
        {
            var contactId = DeskConversations.ContactOf(await threads.GetAsync(threadId, cancellationToken).ConfigureAwait(false));
            sourceId = await contacts.GetSourceIdAsync(contactId, cancellationToken).ConfigureAwait(false)
                ?? await contacts.AddToInboxAsync(contactId, cancellationToken).ConfigureAwait(false);
        }

        // AgentCore makes the row too, as it answers the call; whichever comes second finds it.
        var record = await conversations.CreateAsync(conversationId, cancellationToken).ConfigureAwait(false);

        var custom = new ChatwootIds(threadId, sourceId).Write(record.Custom);

        if (caller is not null)
        {
            custom = CallerNumber.Write(custom, caller);
        }

        await conversations.SetCustomAsync(conversationId, custom, cancellationToken).ConfigureAwait(false);

        return brief;
    }

    private async Task<(int ThreadId, string? SourceId, string? Brief)> FindThreadAsync(string? e164, CancellationToken cancellationToken)
    {
        if (e164 is null)
        {
            var stranger = await contacts.CreateAsync(UnknownCaller, e164: null, cancellationToken).ConfigureAwait(false);
            return await NewThreadAsync(stranger, cancellationToken).ConfigureAwait(false);
        }

        var waiting = await tags.FindAsync(callback.Value.PhoneField, e164, callback.Value.Label, cancellationToken).ConfigureAwait(false);

        if (waiting.Count > 0)
        {
            var newest = waiting.Max();
            return (newest, null, await BriefAsync(newest, cancellationToken).ConfigureAwait(false));
        }

        var known = await contacts.FindAsync(e164, cancellationToken).ConfigureAwait(false);

        if (known is not null && await contacts.FindInboxConversationAsync(known.Id, cancellationToken).ConfigureAwait(false) is { } open)
        {
            return (open, known.SourceId, await BriefAsync(open, cancellationToken).ConfigureAwait(false));
        }

        var contact = known ?? await contacts.CreateAsync(visitorPhone.Display(e164), e164, cancellationToken).ConfigureAwait(false);
        return await NewThreadAsync(contact, cancellationToken).ConfigureAwait(false);
    }

    // The thread stays pending, unlike the call log's: the AI holds it for the length of the call.
    private async Task<(int ThreadId, string? SourceId, string? Brief)> NewThreadAsync(DeskPhoneContact contact, CancellationToken cancellationToken)
    {
        var sourceId = contact.SourceId ?? await contacts.AddToInboxAsync(contact.Id, cancellationToken).ConfigureAwait(false);
        var created = await contacts.CreateConversationAsync(contact.Id, sourceId, cancellationToken).ConfigureAwait(false);

        return (created, sourceId, null);
    }

    private async Task<string?> BriefAsync(int threadId, CancellationToken cancellationToken)
        => PhoneBrief.Of(await notes.FindNewestAsync(threadId, HandoffNote.Heading, cancellationToken).ConfigureAwait(false));
}
