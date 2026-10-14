using System.Text.Json.Nodes;

using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;

namespace HubCore.Desk;

/// <summary>
/// Posts into a Desk thread as the bot. Everything the Hub posts goes through here, so every line of the conversation
/// carries its channel stamp.
/// </summary>
internal sealed class DeskLines([FromKeyedServices(DeskIdentities.Bot)] ChatwootClient bot)
{
    /// <summary>Posts one line of the conversation.</summary>
    /// <param name="conversationId">The Desk conversation's display id.</param>
    /// <param name="content">The words.</param>
    /// <param name="fromVisitor">Whether the Visitor said it, rather than the Agent.</param>
    /// <param name="channel">Where it was said.</param>
    /// <param name="cancellationToken">Cancels the post.</param>
    public Task PostLineAsync(int conversationId, string content, bool fromVisitor, DeskChannel channel, CancellationToken cancellationToken)
        => bot.Messages.CreateAsync(
            conversationId,
            new CreateMessageRequest
            {
                Content = content,
                MessageType = fromVisitor ? MessageType.Incoming : MessageType.Outgoing,
                ContentAttributes = new JsonObject { [DeskChannelStamp.Attribute] = DeskChannelStamp.Of(channel) },
            },
            cancellationToken);

    /// <summary>
    /// Posts a private note, which only staff see. A note carries no channel stamp: it is staff's, not a line of the
    /// conversation, and no catch-up reads it.
    /// </summary>
    /// <param name="conversationId">The Desk conversation's display id.</param>
    /// <param name="content">The words.</param>
    /// <param name="sourceId">An id to find the note by later, or <see langword="null"/> for none.</param>
    /// <param name="cancellationToken">Cancels the post.</param>
    public Task PostNoteAsync(int conversationId, string content, string? sourceId, CancellationToken cancellationToken)
        => bot.Messages.CreateAsync(
            conversationId,
            new CreateMessageRequest { Content = content, Private = true, SourceId = sourceId },
            cancellationToken);
}
