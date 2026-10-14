using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>Inboxes, through the Public API.</summary>
public sealed class PublicInboxesClient
{
    private readonly ChatwootConnection connection;

    internal PublicInboxesClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>Reads an inbox: its name, time zone, and working hours.</summary>
    /// <param name="inboxIdentifier">The inbox's public identifier.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The inbox.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<PublicInbox> GetAsync(string inboxIdentifier, CancellationToken cancellationToken = default)
        => connection.SendAsync<PublicInbox>(
            HttpMethod.Get, connection.Public(PublicClient.InboxRoute(inboxIdentifier)), body: null, ChatwootCredential.None, cancellationToken);
}
