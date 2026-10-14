namespace HubCore.Chatwoot;

/// <summary>Reads staff's private notes back. <see cref="ChatwootClient"/> forwards to this class.</summary>
internal sealed class ChatwootNotes(ChatwootApi api)
{
    /// <summary>
    /// The newest private note that starts with <paramref name="heading"/>. Only the newest page is read: a phone call
    /// waits on this, and a note older than a page is history, not the reason for this call.
    /// </summary>
    internal async Task<string?> FindNewestAsync(int conversationId, string heading, CancellationToken cancellationToken)
    {
        var page = await api.GetAsServiceAsync($"{api.ConversationUrl(conversationId)}/messages", cancellationToken).ConfigureAwait(false);

        return page.GetProperty("payload").EnumerateArray()
            .Select(ChatwootMessage.Read)
            .Where(m => m.Private && m.Content is not null && m.Content.StartsWith(heading, StringComparison.Ordinal))
            .MaxBy(m => m.Id)?.Content;
    }
}
