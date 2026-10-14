using System.Globalization;
using System.Net;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace HubCore.Chatwoot;

/// <summary>
/// The service user's calls that tie a phone number to a contact and to that contact's one conversation in the
/// inbox. <see cref="ChatwootClient"/> stays the one entry point and forwards to this class.
/// </summary>
internal sealed class ChatwootPhoneContacts(ChatwootApi api)
{
    private ChatwootOptions Settings => api.Settings;

    private string Account => api.Account;

    /// <summary>The contact whose phone number is exactly <paramref name="e164"/>. Chatwoot allows one.</summary>
    /// <param name="e164">The number in E.164.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact, or null when nobody has the number.</returns>
    internal async Task<ChatwootPhoneContact?> FindPhoneContactAsync(string e164, CancellationToken cancellationToken)
    {
        var found = await api.GetAsServiceAsync($"{Account}/contacts/search?q={Uri.EscapeDataString(e164)}", cancellationToken)
            .ConfigureAwait(false);

        // Chatwoot's search also matches part of a number, so only the exact one counts.
        return found.GetProperty("payload").EnumerateArray()
            .Where(c => c.TryGetProperty("phone_number", out var phone) && phone.GetString() == e164)
            .Select(c => new ChatwootPhoneContact(c.GetProperty("id").GetInt32(), SourceIdIn(c)))
            .FirstOrDefault();
    }

    /// <summary>Creates a contact in the inbox, with a phone number when one is known.</summary>
    /// <param name="name">The contact's name.</param>
    /// <param name="e164">The number in E.164, or <see langword="null"/> for a caller whose number did not come through.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>
    /// The new contact; or, when Chatwoot answers that the number is taken, the contact that has it, made
    /// a moment ago by another copy or a person.
    /// </returns>
    internal async Task<ChatwootPhoneContact> CreatePhoneContactAsync(string name, string? e164, CancellationToken cancellationToken)
    {
        var body = new JsonObject { ["name"] = name };

        if (e164 is not null)
        {
            body["phone_number"] = e164;
        }

        body["inbox_id"] = Settings.InboxId;

        using var response = await api.SendAsync(HttpMethod.Post, $"{Account}/contacts", body, cancellationToken, Settings.ServiceToken)
            .ConfigureAwait(false);

        if (response.StatusCode == HttpStatusCode.UnprocessableEntity
            && e164 is not null
            && await FindPhoneContactAsync(e164, cancellationToken).ConfigureAwait(false) is { } taken)
        {
            return taken;
        }

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);

        var created = (await response.Content.ReadFromJsonAsync<JsonElement>(cancellationToken).ConfigureAwait(false)).GetProperty("payload");

        return new ChatwootPhoneContact(
            created.GetProperty("contact").GetProperty("id").GetInt32(),
            created.TryGetProperty("contact_inbox", out var inbox) && inbox.ValueKind == JsonValueKind.Object
                ? inbox.GetProperty("source_id").GetString()
                : null);
    }

    /// <summary>Gives a contact a place in the inbox.</summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact's key in the inbox.</returns>
    internal async Task<string> AddContactToInboxAsync(int contactId, CancellationToken cancellationToken)
    {
        var added = await api.ReadAsync(
                HttpMethod.Post, string.Create(CultureInfo.InvariantCulture, $"{Account}/contacts/{contactId}/contact_inboxes"), new JsonObject { ["inbox_id"] = Settings.InboxId }, cancellationToken, Settings.ServiceToken)
            .ConfigureAwait(false);

        return added.GetProperty("source_id").GetString()!;
    }

    /// <summary>
    /// The contact's newest conversation in the inbox. With "Reopen same conversation" on,
    /// a contact has one.
    /// </summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The conversation's display id, or null when it has none there.</returns>
    internal async Task<int?> FindInboxConversationAsync(int contactId, CancellationToken cancellationToken)
    {
        var listed = await api.GetAsServiceAsync(string.Create(CultureInfo.InvariantCulture, $"{Account}/contacts/{contactId}/conversations"), cancellationToken).ConfigureAwait(false);

        return listed.GetProperty("payload").EnumerateArray()
            .Where(c => c.GetProperty("inbox_id").GetInt32() == Settings.InboxId)
            .Select(c => (int?)c.GetProperty("id").GetInt32())
            .FirstOrDefault();
    }

    /// <summary>
    /// Starts a conversation in the inbox, as the service user. While a bot is connected to
    /// the inbox Chatwoot makes it pending whatever status is asked for (probe, 2026-10-01), so
    /// <see cref="ResolveConversationAsync"/> closes it.
    /// </summary>
    /// <param name="contactId">The contact's id.</param>
    /// <param name="sourceId">The contact's key in the inbox.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The conversation's display id, and whether it is new: only a conversation with no messages is.</returns>
    internal async Task<ChatwootCreatedConversation> CreateConversationAsync(int contactId, string sourceId, CancellationToken cancellationToken)
    {
        var body = new JsonObject { ["source_id"] = sourceId, ["inbox_id"] = Settings.InboxId, ["contact_id"] = contactId };

        var created = await api.ReadAsync(HttpMethod.Post, $"{Account}/conversations", body, cancellationToken, Settings.ServiceToken)
            .ConfigureAwait(false);

        var fresh = created.TryGetProperty("messages", out var messages)
            && messages.ValueKind == JsonValueKind.Array && messages.GetArrayLength() == 0
            && (!created.TryGetProperty("last_non_activity_message", out var last) || last.ValueKind == JsonValueKind.Null);

        return new ChatwootCreatedConversation(created.GetProperty("id").GetInt32(), fresh);
    }

    /// <summary>Resolves a conversation, as the service user, so it waits in nobody's queue.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    internal async Task ResolveConversationAsync(int conversationId, CancellationToken cancellationToken)
    {
        using var response = await api.SendAsync(
                HttpMethod.Post, $"{api.ConversationUrl(conversationId)}/toggle_status", new JsonObject { ["status"] = "resolved" }, cancellationToken, Settings.ServiceToken)
            .ConfigureAwait(false);

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);
    }

    /// <summary>
    /// A contact's key in the inbox. A web visitor's thread is with a contact that has no phone, so only a read
    /// by id finds the key the tools address the visitor by.
    /// </summary>
    internal async Task<string?> GetSourceIdAsync(int contactId, CancellationToken cancellationToken)
    {
        var shown = await api.GetAsServiceAsync(string.Create(CultureInfo.InvariantCulture, $"{Account}/contacts/{contactId}"), cancellationToken)
            .ConfigureAwait(false);

        return SourceIdIn(shown.GetProperty("payload"));
    }

    private string? SourceIdIn(JsonElement contact)
        => contact.TryGetProperty("contact_inboxes", out var inboxes) && inboxes.ValueKind == JsonValueKind.Array
            ? inboxes.EnumerateArray()
                .Where(i => i.GetProperty("inbox").GetProperty("id").GetInt32() == Settings.InboxId)
                .Select(i => i.GetProperty("source_id").GetString())
                .FirstOrDefault()
            : null;
}
