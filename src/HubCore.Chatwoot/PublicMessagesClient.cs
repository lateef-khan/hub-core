using System.Globalization;

using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>A contact's messages, through the Public API.</summary>
public sealed class PublicMessagesClient
{
    private readonly ChatwootConnection connection;

    internal PublicMessagesClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>
    /// One page of a conversation's messages, as the contact sees them: no private notes. A conversation
    /// that is not this contact's answers <c>404</c>.
    /// </summary>
    /// <param name="inboxIdentifier">The inbox's public identifier.</param>
    /// <param name="contactIdentifier">The contact's key in the inbox (its <c>source_id</c>).</param>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="before">Only messages older than this message id; <see langword="null"/> for the newest page.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Up to 20 messages, oldest first.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<IReadOnlyList<Message>> ListAsync(
        string inboxIdentifier, string contactIdentifier, int conversationId, int? before = null, CancellationToken cancellationToken = default)
    {
        var route = string.Create(
                CultureInfo.InvariantCulture, $"{PublicClient.ContactRoute(inboxIdentifier, contactIdentifier)}/conversations/{conversationId}/messages")
            + (before is { } id ? string.Create(CultureInfo.InvariantCulture, $"?before={id}") : string.Empty);

        return connection.SendAsync<IReadOnlyList<Message>>(HttpMethod.Get, connection.Public(route), body: null, ChatwootCredential.None, cancellationToken);
    }
}
