using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>A conversation's labels, through the Application API.</summary>
public sealed class ConversationLabelsClient
{
    private readonly ChatwootConnection connection;

    internal ConversationLabelsClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>A conversation's labels.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The labels.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<IReadOnlyList<string>> ListAsync(int conversationId, CancellationToken cancellationToken = default)
    {
        var listed = await connection.SendAsync<PayloadEnvelope<IReadOnlyList<string>>>(
                HttpMethod.Get, connection.Account(Route(conversationId)), body: null, ChatwootCredential.Application, cancellationToken)
            .ConfigureAwait(false);

        return listed.Payload ?? [];
    }

    /// <summary>
    /// Sets a conversation's labels. Chatwoot replaces the whole list, so send every label to keep. A
    /// label need not be defined in the account.
    /// </summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="request">The labels.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The labels the conversation has now.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<IReadOnlyList<string>> AddAsync(int conversationId, AddLabelsRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        var saved = await connection.SendAsync<PayloadEnvelope<IReadOnlyList<string>>>(
                HttpMethod.Post, connection.Account(Route(conversationId)), request, ChatwootCredential.Application, cancellationToken)
            .ConfigureAwait(false);

        return saved.Payload ?? [];
    }

    private static string Route(int conversationId) => $"{ConversationsClient.Route(conversationId)}/labels";
}
