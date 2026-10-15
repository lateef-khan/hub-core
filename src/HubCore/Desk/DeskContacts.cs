using System.Net;
using System.Text.Json;
using System.Text.Json.Nodes;

using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;

namespace HubCore.Desk;

/// <summary>Reads and changes the contacts of the Desk through the staff API, as the service user.</summary>
internal sealed class DeskContacts([FromKeyedServices(DeskIdentities.Service)] ChatwootClient service)
{
    private const string UnstatedRefusal = "refused";

    /// <summary>
    /// A contact's conversations in the inboxes the service user belongs to, as the service user: the bot token cannot
    /// list them.
    /// </summary>
    /// <param name="contactId">The contact's id in the account.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The conversations, newest first.</returns>
    public Task<IReadOnlyList<Conversation>> ListConversationsAsync(int contactId, CancellationToken cancellationToken)
        => service.Contacts.ListConversationsAsync(contactId, cancellationToken);

    /// <summary>Saves an email on a contact. It never merges contacts, so an email another contact has is refused.</summary>
    /// <param name="contactId">The contact's id in the account.</param>
    /// <param name="email">The email.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Saved, or refused with Chatwoot's reason.</returns>
    public Task<DeskContactUpdate> UpdateEmailAsync(int contactId, string email, CancellationToken cancellationToken)
        => UpdateAsync(contactId, new UpdateContactRequest { Email = email }, cancellationToken);

    /// <summary>Sets custom fields on a contact. Chatwoot keeps the contact's other custom fields.</summary>
    /// <param name="contactId">The contact's id in the account.</param>
    /// <param name="values">Each field's key and its value.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Saved, or refused with Chatwoot's reason.</returns>
    public Task<DeskContactUpdate> UpdateAttributesAsync(
        int contactId, IReadOnlyDictionary<string, string> values, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(values);

        var attributes = new JsonObject();

        foreach (var (key, value) in values)
        {
            attributes[key] = value;
        }

        return UpdateAsync(contactId, new UpdateContactRequest { CustomAttributes = attributes }, cancellationToken);
    }

    private async Task<DeskContactUpdate> UpdateAsync(int contactId, UpdateContactRequest request, CancellationToken cancellationToken)
    {
        try
        {
            _ = await service.Contacts.UpdateAsync(contactId, request, cancellationToken).ConfigureAwait(false);

            return DeskContactUpdate.Saved;
        }
        catch (ChatwootApiException refused) when (refused.StatusCode == HttpStatusCode.UnprocessableEntity)
        {
            return new DeskContactUpdate(ReasonOf(refused.ResponseBody));
        }
    }

    private static string ReasonOf(string body)
    {
        try
        {
            return JsonNode.Parse(body)?["message"]?.GetValue<string>() ?? UnstatedRefusal;
        }
        catch (Exception e) when (e is JsonException or InvalidOperationException)
        {
            return UnstatedRefusal;
        }
    }
}
