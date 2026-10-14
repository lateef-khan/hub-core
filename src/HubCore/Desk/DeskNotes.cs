using HubCore.Chatwoot;

namespace HubCore.Desk;

/// <summary>Reads staff's private notes back.</summary>
internal sealed class DeskNotes([FromKeyedServices(DeskIdentities.Service)] ChatwootClient service)
{
    /// <summary>
    /// The newest private note that starts with <paramref name="heading"/>. Only the newest page is read: a phone call
    /// waits on this, and a note older than a page is history, not the reason for this call.
    /// </summary>
    /// <param name="conversationId">The Desk conversation's display id.</param>
    /// <param name="heading">What the note starts with.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The note's words, or <see langword="null"/> when the newest page holds none.</returns>
    public async Task<string?> FindNewestAsync(int conversationId, string heading, CancellationToken cancellationToken)
    {
        var page = await service.Messages.ListAsync(conversationId, before: null, cancellationToken).ConfigureAwait(false);

        return page
            .Where(m => m.Private && m.Content is not null && m.Content.StartsWith(heading, StringComparison.Ordinal))
            .MaxBy(m => m.Id)?.Content;
    }
}
