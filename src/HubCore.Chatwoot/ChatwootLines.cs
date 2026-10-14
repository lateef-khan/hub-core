using System.Text.Json.Nodes;

namespace HubCore.Chatwoot;

/// <summary>
/// Posts into a thread. Everything the client posts goes through here, so every line of the conversation carries its
/// channel stamp.
/// </summary>
internal sealed class ChatwootLines(ChatwootApi api)
{
    internal async Task PostAsync(int conversationId, string content, bool fromCustomer, ChatwootChannel channel, CancellationToken cancellationToken)
    {
        var body = new JsonObject
        {
            ["content"] = content,
            ["message_type"] = ChatwootMessageTypeWire.Of(fromCustomer ? ChatwootMessageType.Incoming : ChatwootMessageType.Outgoing),
            ["content_attributes"] = new JsonObject { [ChatwootChannelStamp.Attribute] = ChatwootChannelStamp.Of(channel) },
        };

        await SendAsync(conversationId, body, cancellationToken).ConfigureAwait(false);
    }

    // A note carries no channel stamp: it is staff's, not a line of the conversation, and no catch-up reads it.
    internal async Task PostNoteAsync(int conversationId, string content, string? sourceId, CancellationToken cancellationToken)
    {
        var body = new JsonObject
        {
            ["content"] = content,
            ["message_type"] = ChatwootMessageTypeWire.Of(ChatwootMessageType.Outgoing),
            ["private"] = true,
        };

        if (sourceId is not null)
        {
            body["source_id"] = sourceId;
        }

        await SendAsync(conversationId, body, cancellationToken).ConfigureAwait(false);
    }

    private async Task SendAsync(int conversationId, JsonObject body, CancellationToken cancellationToken)
    {
        using var response = await api.SendAsync(HttpMethod.Post, $"{api.ConversationUrl(conversationId)}/messages", body, cancellationToken)
            .ConfigureAwait(false);

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);
    }
}
