using System.Globalization;

using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>Conversations, through the Application API.</summary>
public sealed class ConversationsClient
{
    private readonly ChatwootConnection connection;

    internal ConversationsClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>Reads one conversation.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The conversation.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<Conversation> GetAsync(int conversationId, CancellationToken cancellationToken = default)
        => connection.SendAsync<Conversation>(
            HttpMethod.Get, connection.Account(Route(conversationId)), body: null, ChatwootCredential.Application, cancellationToken);

    /// <summary>
    /// Creates a conversation. With "lock to single conversation" on, Chatwoot answers with the
    /// contact's existing one, messages and all.
    /// </summary>
    /// <param name="request">The conversation.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The conversation.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<Conversation> CreateAsync(CreateConversationRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<Conversation>(
            HttpMethod.Post, connection.Account("conversations"), request, ChatwootCredential.Application, cancellationToken);
    }

    /// <summary>The conversations that match every condition, one page at a time.</summary>
    /// <param name="request">The conditions.</param>
    /// <param name="page">The page, from 1.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>
    /// One page of conversations, with how many match. Chatwoot does not say whether more follow, so
    /// <see cref="PagedResult{T}.HasMore"/> is <see langword="null"/>; an empty page is the end.
    /// </returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<PagedResult<Conversation>> FilterAsync(
        ConversationFilterRequest request, int page = 1, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        var found = await connection.SendAsync<ConversationPageEnvelope>(
                HttpMethod.Post,
                connection.Account(string.Create(CultureInfo.InvariantCulture, $"conversations/filter?page={page}")),
                request,
                ChatwootCredential.Application,
                cancellationToken)
            .ConfigureAwait(false);

        return new PagedResult<Conversation>
        {
            Items = found.Payload ?? throw new System.Text.Json.JsonException("Chatwoot answered with no payload."),
            Page = page,
            TotalCount = found.Meta?.AllCount,
        };
    }

    /// <summary>
    /// Changes a conversation's status. An agent bot that opens a pending conversation runs Chatwoot's
    /// bot handoff, which alerts staff.
    /// </summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="request">The new status.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The status it has now.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<ToggleStatusResponse> ToggleStatusAsync(
        int conversationId, ToggleStatusRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        var toggled = await connection.SendAsync<PayloadEnvelope<ToggleStatusResponse>>(
                HttpMethod.Post, connection.Account($"{Route(conversationId)}/toggle_status"), request, ChatwootCredential.Application, cancellationToken)
            .ConfigureAwait(false);

        return toggled.Required();
    }

    /// <summary>
    /// Sets a conversation's custom attributes. Chatwoot replaces the whole set, so send every key
    /// to keep; it keeps a value only for a key defined for conversations.
    /// </summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="request">The custom attributes.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task UpdateCustomAttributesAsync(
        int conversationId, UpdateCustomAttributesRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync(
            HttpMethod.Post, connection.Account($"{Route(conversationId)}/custom_attributes"), request, ChatwootCredential.Application, cancellationToken);
    }

    internal static string Route(int conversationId) => string.Create(CultureInfo.InvariantCulture, $"conversations/{conversationId}");
}
