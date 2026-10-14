using System.Globalization;

using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>Messages, through the Application API.</summary>
public sealed class MessagesClient
{
    private readonly ChatwootConnection connection;

    internal MessagesClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>
    /// One page of a conversation's messages, private notes included: the newest page, or the page
    /// before a message.
    /// </summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="before">Only messages older than this message id; <see langword="null"/> for the newest page.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Up to 20 messages, oldest first.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<IReadOnlyList<Message>> ListAsync(int conversationId, int? before = null, CancellationToken cancellationToken = default)
    {
        var route = $"{ConversationsClient.Route(conversationId)}/messages"
            + (before is { } id ? string.Create(CultureInfo.InvariantCulture, $"?before={id}") : string.Empty);

        var listed = await connection.SendAsync<PayloadEnvelope<IReadOnlyList<Message>>>(
                HttpMethod.Get, connection.Account(route), body: null, ChatwootCredential.Application, cancellationToken)
            .ConfigureAwait(false);

        return listed.Required();
    }

    /// <summary>Posts a message, or a private note, into a conversation.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="request">The message.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The message as saved.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<Message> CreateAsync(int conversationId, CreateMessageRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<Message>(
            HttpMethod.Post,
            connection.Account($"{ConversationsClient.Route(conversationId)}/messages"),
            request,
            ChatwootCredential.Application,
            cancellationToken);
    }

    /// <summary>
    /// Searches the messages of every conversation the caller can see, private notes included. The
    /// search index can lag behind a new message.
    /// </summary>
    /// <param name="query">The text to look for.</param>
    /// <param name="page">The page, from 1.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>
    /// One page of matching messages. Chatwoot gives no counts here, so <see cref="PagedResult{T}.HasMore"/>
    /// and <see cref="PagedResult{T}.TotalCount"/> are <see langword="null"/>; an empty page is the end.
    /// </returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<PagedResult<Message>> SearchAsync(string query, int page = 1, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(query);

        var found = await connection.SendAsync<PayloadEnvelope<MessageSearchPayload>>(
                HttpMethod.Get,
                connection.Account(string.Create(CultureInfo.InvariantCulture, $"search/messages?q={Uri.EscapeDataString(query)}&page={page}")),
                body: null,
                ChatwootCredential.Application,
                cancellationToken)
            .ConfigureAwait(false);

        return new PagedResult<Message> { Items = found.Required().Messages!, Page = page };
    }

    private sealed class MessageSearchPayload : IChatwootReply
    {
        public IReadOnlyList<Message>? Messages { get; init; }

        void IChatwootReply.Check() => _ = Messages ?? throw new System.Text.Json.JsonException("The reply has no messages.");
    }
}
