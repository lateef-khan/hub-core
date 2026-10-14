using System.Globalization;

using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>Contacts, through the Application API.</summary>
public sealed class ContactsClient
{
    private readonly ChatwootConnection connection;

    internal ContactsClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>
    /// Searches contacts by name, email, phone number, or identifier. Chatwoot matches part of a value,
    /// so <c>+1201</c> finds every number that holds it.
    /// </summary>
    /// <param name="query">The text to look for.</param>
    /// <param name="page">The page, from 1.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>One page of contacts, with whether more follow and how many match.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<PagedResult<Contact>> SearchAsync(string query, int page = 1, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(query);

        var found = await connection.SendAsync<ContactPageEnvelope>(
                HttpMethod.Get,
                connection.Account(string.Create(CultureInfo.InvariantCulture, $"contacts/search?q={Uri.EscapeDataString(query)}&page={page}")),
                body: null,
                ChatwootCredential.Application,
                cancellationToken)
            .ConfigureAwait(false);

        return new PagedResult<Contact>
        {
            Items = found.Payload ?? throw new System.Text.Json.JsonException("Chatwoot answered with no payload."),
            Page = found.Meta?.CurrentPage ?? page,
            HasMore = found.Meta?.HasMore,
            TotalCount = found.Meta?.Count,
        };
    }

    /// <summary>Reads one contact.</summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact, with its inboxes.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<Contact> GetAsync(int contactId, CancellationToken cancellationToken = default)
    {
        var shown = await connection.SendAsync<PayloadEnvelope<Contact>>(
                HttpMethod.Get, connection.Account(Route(contactId)), body: null, ChatwootCredential.Application, cancellationToken)
            .ConfigureAwait(false);

        return shown.Required();
    }

    /// <summary>Creates a contact.</summary>
    /// <param name="request">The contact.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The new contact, and its place in the inbox the request named.</returns>
    /// <exception cref="ChatwootApiException">
    /// Chatwoot refused the call, such as <c>422</c> for a phone number or email another contact has.
    /// </exception>
    public async Task<CreateContactResponse> CreateAsync(CreateContactRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        var created = await connection.SendAsync<PayloadEnvelope<CreateContactResponse>>(
                HttpMethod.Post, connection.Account("contacts"), request, ChatwootCredential.Application, cancellationToken)
            .ConfigureAwait(false);

        return created.Required();
    }

    /// <summary>Updates a contact's fields.</summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="request">The fields to change.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact as saved.</returns>
    /// <exception cref="ChatwootApiException">
    /// Chatwoot refused the call, such as <c>422</c> for a phone number or email another contact has.
    /// </exception>
    public async Task<Contact> UpdateAsync(int contactId, UpdateContactRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        var updated = await connection.SendAsync<PayloadEnvelope<Contact>>(
                HttpMethod.Patch, connection.Account(Route(contactId)), request, ChatwootCredential.Application, cancellationToken)
            .ConfigureAwait(false);

        return updated.Required();
    }

    /// <summary>
    /// A contact's conversations, newest first. A plain agent sees only conversations in inboxes it is
    /// a member of.
    /// </summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The conversations.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<IReadOnlyList<Conversation>> ListConversationsAsync(int contactId, CancellationToken cancellationToken = default)
    {
        var listed = await connection.SendAsync<PayloadEnvelope<IReadOnlyList<Conversation>>>(
                HttpMethod.Get, connection.Account($"{Route(contactId)}/conversations"), body: null, ChatwootCredential.Application, cancellationToken)
            .ConfigureAwait(false);

        return listed.Required();
    }

    /// <summary>Gives a contact a place in an inbox.</summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="request">The inbox, and the key when the caller chooses it.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact's place in the inbox.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<ContactInbox> CreateContactInboxAsync(int contactId, CreateContactInboxRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<ContactInbox>(
            HttpMethod.Post, connection.Account($"{Route(contactId)}/contact_inboxes"), request, ChatwootCredential.Application, cancellationToken);
    }

    private static string Route(int contactId) => string.Create(CultureInfo.InvariantCulture, $"contacts/{contactId}");
}
