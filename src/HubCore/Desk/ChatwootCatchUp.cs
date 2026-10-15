using AgentCore.Application.Conversation;
using AgentCore.Application.Ports;

using Microsoft.Extensions.AI;

namespace HubCore.Desk;

/// <summary>
/// Before an AI turn, copies into the AgentCore copy the Chatwoot messages it missed.
/// </summary>
internal sealed class ChatwootCatchUp(VisitorMessages visitorMessages, IConversations conversations)
{
    /// <summary>How many pages are read back when the copy has no bookmark.</summary>
    public const int PagesWithNoBookmark = 2;

    private const DeskChannel OwnChannel = DeskChannel.Web;

    /// <summary>
    /// Appends what the copy is missing, oldest first, then files the Chatwoot ids and moves the
    /// bookmark in one write.
    /// </summary>
    /// <param name="copy">The AgentCore conversation, as read just before the turn.</param>
    /// <param name="ids">The Chatwoot conversation and the visitor's key.</param>
    /// <param name="turnMessageId">The message the visitor just sent. The turn itself carries it.</param>
    /// <param name="newestPage">The newest page of messages, already read to prove the visitor owns the conversation.</param>
    /// <param name="cancellationToken">Cancels the work.</param>
    /// <returns>The ordinal the turn's first row takes.</returns>
    public async Task<int> CatchUpAsync(
        ConversationRecord copy,
        ChatwootIds ids,
        int turnMessageId,
        IReadOnlyList<DeskMessage> newestPage,
        CancellationToken cancellationToken)
    {
        var through = ChatwootBookmark.Read(copy.Custom);
        var nextOrdinal = copy.NextOrdinal;

        var read = await ReadBackAsync(ids.VisitorKey, ids.ConversationId, through, newestPage, cancellationToken).ConfigureAwait(false);

        // The staff part runs from the first staff message to the last; the customer's messages
        // after the last one wait in `after`, since the next staff message pulls them into it.
        var phase = new List<DeskMessage>();
        var after = new List<DeskMessage>();
        var elsewhere = new List<DeskMessage>();

        async Task AppendAsync(ChatMessage words)
        {
            var row = await conversations.AppendMessageAsync(copy.ConversationId, words, cancellationToken).ConfigureAwait(false);
            nextOrdinal = row.Ordinal + 1;
        }

        async Task EndPhaseAsync()
        {
            if (phase.Count > 0)
            {
                await AppendAsync(StaffPhaseNote.For(phase)).ConfigureAwait(false);
                phase.Clear();
            }

            foreach (var message in after)
            {
                await AppendAsync(new ChatMessage(ChatRole.User, message.Content)).ConfigureAwait(false);
            }

            after.Clear();
        }

        async Task EndElsewhereAsync()
        {
            if (elsewhere.Count > 0)
            {
                await AppendAsync(ChannelNote.For(elsewhere[0].Channel, elsewhere)).ConfigureAwait(false);
                elsewhere.Clear();
            }
        }

        foreach (var message in read.Where(m => m.Id > (through ?? 0) && m.Id != turnMessageId && !string.IsNullOrEmpty(m.Content)).OrderBy(m => m.Id))
        {
            if (message.Channel != OwnChannel)
            {
                // Lines before the other channel's stretch are older, so they go in first.
                await EndPhaseAsync().ConfigureAwait(false);

                if (elsewhere.Count > 0 && elsewhere[0].Channel != message.Channel)
                {
                    await EndElsewhereAsync().ConfigureAwait(false);
                }

                elsewhere.Add(message);
                continue;
            }

            await EndElsewhereAsync().ConfigureAwait(false);

            switch (message.Sender)
            {
                case DeskSender.Staff:
                    phase.AddRange(after);
                    after.Clear();
                    phase.Add(message);
                    break;

                case DeskSender.Visitor when phase.Count > 0:
                    after.Add(message);
                    break;

                case DeskSender.Visitor:
                    await AppendAsync(new ChatMessage(ChatRole.User, message.Content)).ConfigureAwait(false);
                    break;

                // The Agent's own answers are in the copy already, unless a sweep dropped them.
                case DeskSender.Bot when through is null:
                    await EndPhaseAsync().ConfigureAwait(false);
                    await AppendAsync(new ChatMessage(ChatRole.Assistant, message.Content)).ConfigureAwait(false);
                    break;
            }
        }

        await EndElsewhereAsync().ConfigureAwait(false);
        await EndPhaseAsync().ConfigureAwait(false);

        var newest = read.Count == 0 ? through : read.Max(m => m.Id);

        if (ChatwootIds.Read(copy.Custom) != ids || newest != through)
        {
            var custom = ids.Write(copy.Custom);

            if (newest is { } bookmark)
            {
                custom = ChatwootBookmark.Write(custom, bookmark);
            }

            await conversations.SetCustomAsync(copy.ConversationId, custom, cancellationToken).ConfigureAwait(false);
        }

        return nextOrdinal;
    }

    /// <summary>
    /// Pages back from <paramref name="newestPage"/> until a page reaches the bookmark, or, with no
    /// bookmark, until <see cref="PagesWithNoBookmark"/> pages are read.
    /// </summary>
    private async Task<List<DeskMessage>> ReadBackAsync(
        string sourceId, int chatwootConversationId, int? through, IReadOnlyList<DeskMessage> newestPage, CancellationToken cancellationToken)
    {
        var read = new List<DeskMessage>(newestPage);
        var page = newestPage;
        var pages = 1;

        while (page.Count >= VisitorMessages.PageSize
            && (through is { } bookmark ? page.Min(m => m.Id) > bookmark : pages < PagesWithNoBookmark))
        {
            page = await visitorMessages
                .ListAsync(sourceId, chatwootConversationId, before: page.Min(m => m.Id), cancellationToken)
                .ConfigureAwait(false) ?? [];

            read.AddRange(page);
            pages++;
        }

        return read;
    }
}
