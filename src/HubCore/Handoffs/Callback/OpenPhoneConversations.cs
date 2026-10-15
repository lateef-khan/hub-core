using HubCore.Chatwoot.Models;
using HubCore.Desk;

using Microsoft.Extensions.Options;

namespace HubCore.Handoffs.Callback;

/// <summary>Finds the conversation staff hold with a caller, in the Phone inbox only.</summary>
internal sealed class OpenPhoneConversations(DeskPhoneContacts contacts, DeskContacts conversations, IOptions<DeskOptions> desk)
{
    /// <summary>The newest conversation of the contact with the number that is open in the Phone inbox.</summary>
    /// <param name="e164">The caller's number in E.164.</param>
    /// <param name="cancellationToken">Cancels the calls.</param>
    /// <returns>The conversation, or <see langword="null"/> when the number is no contact's or the contact has none open there.</returns>
    public async Task<Conversation?> FindAsync(string e164, CancellationToken cancellationToken)
    {
        if (await contacts.FindAsync(e164, cancellationToken).ConfigureAwait(false) is not { } contact)
        {
            return null;
        }

        return (await conversations.ListConversationsAsync(contact.Id, cancellationToken).ConfigureAwait(false))
            .Where(c => c.InboxId == desk.Value.PhoneInboxId && DeskConversations.StaffHold(c))
            .MaxBy(c => c.LastActivityAt);
    }
}
