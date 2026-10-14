using HubCore.Desk;
using HubCore.Handoffs.Bot;
using HubCore.Handoffs.Model;

using Microsoft.Extensions.Options;

namespace HubCore.Calls;

/// <summary>Queues a call back for a caller the AI could not put through to staff.</summary>
internal sealed class PhoneCallback(
    DeskLines lines,
    DeskConversations conversations,
    DeskTags tags,
    VisitorPhone visitorPhone,
    IOptions<CallbackOptions> options)
{
    public const string Summary = "The caller asked for a person on an AI phone call, and the transfer to staff failed.";

    public async Task QueueAsync(int threadId, string? e164, CancellationToken cancellationToken)
    {
        if (e164 is not null)
        {
            await tags.SetFieldAsync(threadId, options.Value.PhoneField, e164, cancellationToken).ConfigureAwait(false);
            await tags.AddLabelAsync(threadId, options.Value.Label, cancellationToken).ConfigureAwait(false);
        }

        var phone = HandoffNote.Line(e164, e164 is null ? null : visitorPhone.Display(e164));

        await lines.PostNoteAsync(threadId, HandoffNote.Write(phone, HandoffNote.Line(given: null, shown: null), Summary), sourceId: null, cancellationToken)
            .ConfigureAwait(false);

        await conversations.HandToStaffAsync(threadId, cancellationToken).ConfigureAwait(false);
    }
}
