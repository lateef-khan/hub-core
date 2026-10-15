using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;

using Microsoft.Extensions.Options;

namespace HubCore.Desk;

/// <summary>Reads a Visitor's own contact through the inbox's public API, as the Visitor.</summary>
internal sealed class VisitorContacts(
    [FromKeyedServices(DeskIdentities.Bot)] ChatwootClient bot,
    IOptions<DeskOptions> options)
{
    /// <summary>Reads the contact.</summary>
    /// <param name="visitorKey">The Visitor's key: the contact's <c>source_id</c> in the inbox.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact's id, email, and phone number.</returns>
    public Task<PublicContact> GetAsync(string visitorKey, CancellationToken cancellationToken)
        => bot.Public.Contacts.GetAsync(options.Value.InboxIdentifier, visitorKey, cancellationToken);
}
