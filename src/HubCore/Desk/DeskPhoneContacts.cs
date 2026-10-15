using System.Net;

using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;

using Microsoft.Extensions.Options;

namespace HubCore.Desk;

/// <summary>
/// The service user's calls that tie a phone number to a contact and to that contact's one conversation in the Desk
/// Phone inbox.
/// </summary>
internal sealed class DeskPhoneContacts(
    [FromKeyedServices(DeskIdentities.Service)] ChatwootClient service,
    IOptions<DeskOptions> options)
{
    private int InboxId => options.Value.PhoneInboxId;

    /// <summary>The contact whose phone number is exactly <paramref name="e164"/>. Chatwoot allows one.</summary>
    /// <param name="e164">The number in E.164.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact, or <see langword="null"/> when nobody has the number.</returns>
    public async Task<DeskPhoneContact?> FindAsync(string e164, CancellationToken cancellationToken)
    {
        ArgumentException.ThrowIfNullOrEmpty(e164);

        var found = await service.Contacts.SearchAsync(e164, page: 1, cancellationToken).ConfigureAwait(false);

        // Chatwoot's search also matches part of a number, so only the exact one counts.
        return found.Items
            .Where(c => c.PhoneNumber == e164)
            .Select(c => new DeskPhoneContact(c.Id, SourceIdIn(c)))
            .FirstOrDefault();
    }

    /// <summary>Creates a contact in the Phone inbox, with a phone number when one is known.</summary>
    /// <param name="name">The contact's name.</param>
    /// <param name="e164">The number in E.164, or <see langword="null"/> for a caller whose number did not come through.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>
    /// The new contact; or, when Chatwoot answers that the number is taken, the contact that has it, made a moment ago
    /// by another copy or a person.
    /// </returns>
    public async Task<DeskPhoneContact> CreateAsync(string name, string? e164, CancellationToken cancellationToken)
    {
        try
        {
            var created = await service.Contacts
                .CreateAsync(new CreateContactRequest { Name = name, PhoneNumber = e164, InboxId = InboxId }, cancellationToken)
                .ConfigureAwait(false);

            return new DeskPhoneContact(
                created.Contact?.Id ?? throw new InvalidOperationException("Chatwoot created a contact and did not name it."),
                created.ContactInbox?.SourceId);
        }
        catch (ChatwootApiException refused) when (refused.StatusCode == HttpStatusCode.UnprocessableEntity && e164 is not null)
        {
            if (await FindAsync(e164, cancellationToken).ConfigureAwait(false) is { } taken)
            {
                return taken;
            }

            throw;
        }
    }

    /// <summary>
    /// A contact's key in the inbox. A web Visitor's thread is with a contact that has no phone, so only a read by id
    /// finds the key the tools address the Visitor by.
    /// </summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The key, or <see langword="null"/> when the contact has no place in the inbox.</returns>
    public async Task<string?> GetSourceIdAsync(int contactId, CancellationToken cancellationToken)
        => SourceIdIn(await service.Contacts.GetAsync(contactId, cancellationToken).ConfigureAwait(false));

    /// <summary>Gives a contact a place in the inbox.</summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact's key in the inbox.</returns>
    public async Task<string> AddToInboxAsync(int contactId, CancellationToken cancellationToken)
    {
        var added = await service.Contacts
            .CreateContactInboxAsync(contactId, new CreateContactInboxRequest { InboxId = InboxId }, cancellationToken)
            .ConfigureAwait(false);

        return added.SourceId ?? throw new InvalidOperationException("Chatwoot gave the contact a place in the inbox and did not name it.");
    }

    /// <summary>The contact's newest conversation in the Phone inbox. With "Reopen same conversation" on, a contact has one.</summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The conversation's display id, or <see langword="null"/> when it has none there.</returns>
    public async Task<int?> FindInboxConversationAsync(int contactId, CancellationToken cancellationToken)
        => (await service.Contacts.ListConversationsAsync(contactId, cancellationToken).ConfigureAwait(false))
            .Where(c => c.InboxId == InboxId)
            .Select(c => (int?)c.Id)
            .FirstOrDefault();

    /// <summary>
    /// Starts a conversation in the Phone inbox, as the service user. While a bot is connected to the inbox Chatwoot makes it
    /// pending whatever status is asked for.
    /// </summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="sourceId">The contact's key in the inbox.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The conversation's display id.</returns>
    public async Task<int> CreateConversationAsync(int contactId, string sourceId, CancellationToken cancellationToken)
        => (await service.Conversations
            .CreateAsync(new CreateConversationRequest { SourceId = sourceId, InboxId = InboxId, ContactId = contactId }, cancellationToken)
            .ConfigureAwait(false)).Id;

    private string? SourceIdIn(Contact contact)
        => contact.ContactInboxes.Where(i => i.Inbox?.Id == InboxId).Select(i => i.SourceId).FirstOrDefault();
}
