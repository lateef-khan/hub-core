using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>An inbox's contacts, through the Public API.</summary>
public sealed class PublicContactsClient
{
    private readonly ChatwootConnection connection;

    internal PublicContactsClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>Reads a contact, as the contact itself.</summary>
    /// <param name="inboxIdentifier">The inbox's public identifier.</param>
    /// <param name="contactIdentifier">The contact's key in the inbox (its <c>source_id</c>).</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<PublicContact> GetAsync(string inboxIdentifier, string contactIdentifier, CancellationToken cancellationToken = default)
        => connection.SendAsync<PublicContact>(
            HttpMethod.Get,
            connection.Public(PublicClient.ContactRoute(inboxIdentifier, contactIdentifier)),
            body: null,
            ChatwootCredential.None,
            cancellationToken);
}
