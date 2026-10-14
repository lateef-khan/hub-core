using System.Globalization;
using System.Net;
using System.Text.Json;
using System.Text.Json.Nodes;

using Microsoft.Extensions.Options;

namespace HubCore.Chatwoot;

/// <summary>
/// The one entry point to Chatwoot's staff, public, and Platform APIs. A refused call throws
/// <see cref="HttpRequestException"/> carrying Chatwoot's own words.
/// </summary>
public sealed class ChatwootClient(HttpClient http, IOptions<ChatwootOptions> options)
{
    /// <summary>A stop for a conversation that never runs out: 500 pages is 10,000 messages.</summary>
    private const int MaxMessagePages = 500;

    private readonly ChatwootApi api = new(http, options);

    private readonly ChatwootPhoneContacts phoneContacts = new(new ChatwootApi(http, options));

    private readonly ChatwootNotes notes = new(new ChatwootApi(http, options));

    private readonly ChatwootLines lines = new(new ChatwootApi(http, options));

    private ChatwootOptions Settings => api.Settings;

    private string Account => api.Account;

    /// <summary>Posts one line of the conversation, stamped with the channel it was said on.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="content">The words.</param>
    /// <param name="fromCustomer">
    /// <see langword="true"/> for the customer's words, which the API inbox files as the contact's;
    /// <see langword="false"/> for the AI's, which go out as the bot's.
    /// </param>
    /// <param name="channel">Where the line was said.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public Task PostLineAsync(int conversationId, string content, bool fromCustomer, ChatwootChannel channel, CancellationToken cancellationToken)
        => lines.PostAsync(conversationId, content, fromCustomer, channel, cancellationToken);

    /// <summary>
    /// Hands a conversation to staff: status <c>open</c>. From the bot on a pending conversation,
    /// Chatwoot runs its own bot handoff, which alerts staff (<c>Conversation#bot_handoff!</c>).
    /// </summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public async Task HandToStaffAsync(int conversationId, CancellationToken cancellationToken)
    {
        using var response = await api.SendAsync(
                HttpMethod.Post, $"{ConversationUrl(conversationId)}/toggle_status", new JsonObject { ["status"] = "open" }, cancellationToken)
            .ConfigureAwait(false);

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);
    }

    /// <summary>Reads one conversation as the bot.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Its ids, its status, and its contact.</returns>
    public async Task<ChatwootConversation> GetConversationAsync(int conversationId, CancellationToken cancellationToken)
    {
        using var response = await api.SendAsync(HttpMethod.Get, ConversationUrl(conversationId), body: null, cancellationToken)
            .ConfigureAwait(false);

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);

        var shown = await response.Content.ReadFromJsonAsync<JsonElement>(cancellationToken).ConfigureAwait(false);

        return new ChatwootConversation(
            shown.GetProperty("id").GetInt32(),
            shown.GetProperty("uuid").GetGuid(),
            shown.GetProperty("status").GetString()!,
            shown.GetProperty("meta").GetProperty("sender").GetProperty("id").GetInt32());
    }

    /// <summary>Gives a conversation to a team, as the bot.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="teamId">The team, from <see cref="ListTeamsAsync"/>.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public async Task AssignTeamAsync(int conversationId, int teamId, CancellationToken cancellationToken)
    {
        using var response = await api.SendAsync(
                HttpMethod.Post, $"{ConversationUrl(conversationId)}/assignments", new JsonObject { ["team_id"] = teamId }, cancellationToken)
            .ConfigureAwait(false);

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);
    }

    /// <summary>Gives a conversation to one member of staff, as the bot.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="agentId">The agent's Chatwoot user id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public async Task AssignAgentAsync(int conversationId, int agentId, CancellationToken cancellationToken)
    {
        using var response = await api.SendAsync(
                HttpMethod.Post, $"{ConversationUrl(conversationId)}/assignments", new JsonObject { ["assignee_id"] = agentId }, cancellationToken)
            .ConfigureAwait(false);

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);
    }

    /// <summary>Every team in the account, as the service user: the bot token cannot list them.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Each team's id, name, and description.</returns>
    public async Task<IReadOnlyList<ChatwootTeam>> ListTeamsAsync(CancellationToken cancellationToken)
    {
        var teams = await api.GetAsServiceAsync($"{Account}/teams", cancellationToken).ConfigureAwait(false);

        return [.. teams.EnumerateArray().Select(ReadTeam)];
    }

    /// <summary>Every custom field a contact can carry, as the service user.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Each field's key, name, type, and description.</returns>
    public async Task<IReadOnlyList<ChatwootContactField>> ListContactFieldsAsync(CancellationToken cancellationToken)
    {
        var fields = await api.GetAsServiceAsync($"{Account}/custom_attribute_definitions?attribute_model=1", cancellationToken)
            .ConfigureAwait(false);

        return [.. fields.EnumerateArray().Select(f => new ChatwootContactField(
            f.GetProperty("attribute_key").GetString()!,
            f.GetProperty("attribute_display_name").GetString() ?? string.Empty,
            f.GetProperty("attribute_display_type").GetString() ?? string.Empty,
            f.GetProperty("attribute_description").GetString() ?? string.Empty))];
    }

    /// <summary>
    /// A contact's newest conversations, as the service user. A plain agent only sees conversations
    /// in its own inboxes, so the service user must be a member of the inbox.
    /// </summary>
    /// <param name="contactId">The contact's id in the account.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Up to 25 conversations, newest first.</returns>
    public async Task<IReadOnlyList<ChatwootContactConversation>> ListContactConversationsAsync(int contactId, CancellationToken cancellationToken)
    {
        var listed = await api.GetAsServiceAsync(
                string.Create(CultureInfo.InvariantCulture, $"{Account}/contacts/{contactId}/conversations"), cancellationToken)
            .ConfigureAwait(false);

        return [.. listed.GetProperty("payload").EnumerateArray().Select(c => new ChatwootContactConversation(
            c.GetProperty("id").GetInt32(),
            c.GetProperty("status").GetString()!,
            DateTimeOffset.FromUnixTimeSeconds(c.GetProperty("last_activity_at").GetInt64()),
            c.GetProperty("meta").TryGetProperty("team", out var team) && team.ValueKind == JsonValueKind.Object
                ? ReadTeam(team)
                : null))];
    }

    /// <summary>
    /// Sets one of a contact's own fields, such as <c>phone_number</c> or <c>email</c>, through the
    /// staff API. It never merges contacts, so a value another contact has is refused.
    /// </summary>
    /// <param name="contactId">The contact's id in the account.</param>
    /// <param name="field">The field's name in Chatwoot's contact API.</param>
    /// <param name="value">The value to save.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Saved, or refused with Chatwoot's reason.</returns>
    public Task<ChatwootContactUpdate> UpdateContactFieldAsync(int contactId, string field, string value, CancellationToken cancellationToken)
        => UpdateContactAsync(contactId, new JsonObject { [field] = value }, cancellationToken);

    /// <summary>
    /// Sets custom fields on a contact through the staff API. Chatwoot keeps the contact's other
    /// custom fields.
    /// </summary>
    /// <param name="contactId">The contact's id in the account.</param>
    /// <param name="values">Each field's key, from <see cref="ListContactFieldsAsync"/>, and its value.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Saved, or refused with Chatwoot's reason.</returns>
    public Task<ChatwootContactUpdate> UpdateContactAttributesAsync(
        int contactId, IReadOnlyDictionary<string, string> values, CancellationToken cancellationToken)
    {
        var attributes = new JsonObject();

        foreach (var (key, value) in values)
        {
            attributes[key] = value;
        }

        return UpdateContactAsync(contactId, new JsonObject { ["custom_attributes"] = attributes }, cancellationToken);
    }

    /// <summary>
    /// One page of a conversation's messages, as the visitor. Private notes are not on it.
    /// </summary>
    /// <param name="sourceId">The visitor's key.</param>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="before">Only messages older than this message id; <see langword="null"/> for the newest.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>
    /// Up to 20 messages, oldest first; <see langword="null"/> when the conversation is not this visitor's.
    /// </returns>
    public async Task<IReadOnlyList<ChatwootMessage>?> ListMessagesAsync(
        string sourceId, int conversationId, int? before, CancellationToken cancellationToken)
    {
        var url = string.Create(CultureInfo.InvariantCulture, $"{ContactUrl(sourceId)}/conversations/{conversationId}/messages");

        if (before is { } id)
        {
            url += string.Create(CultureInfo.InvariantCulture, $"?before={id}");
        }

        using var response = await http.GetAsync(url, cancellationToken).ConfigureAwait(false);

        if (response.StatusCode == HttpStatusCode.NotFound)
        {
            return null;
        }

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);

        var messages = await response.Content.ReadFromJsonAsync<JsonElement>(cancellationToken).ConfigureAwait(false);

        return [.. messages.EnumerateArray().Select(ChatwootMessage.Read)];
    }

    /// <summary>Reads the visitor's own contact, as the visitor.</summary>
    /// <param name="sourceId">The visitor's key.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The contact's id, email, and phone number.</returns>
    public async Task<ChatwootVisitorContact> GetVisitorContactAsync(string sourceId, CancellationToken cancellationToken)
    {
        using var response = await http.GetAsync(ContactUrl(sourceId), cancellationToken).ConfigureAwait(false);

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);

        var contact = await response.Content.ReadFromJsonAsync<JsonElement>(cancellationToken).ConfigureAwait(false);

        return new ChatwootVisitorContact(
            contact.GetProperty("id").GetInt32(),
            contact.GetProperty("email").GetString(),
            contact.GetProperty("phone_number").GetString());
    }

    /// <summary>Reads the inbox's working hours through its public route.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The time zone and the hours of each day.</returns>
    public async Task<ChatwootInbox> GetInboxAsync(CancellationToken cancellationToken)
    {
        using var response = await http
            .GetAsync($"{Settings.BaseUrl.TrimEnd('/')}/public/api/v1/inboxes/{Settings.InboxIdentifier}", cancellationToken)
            .ConfigureAwait(false);

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);

        var inbox = await response.Content.ReadFromJsonAsync<JsonElement>(cancellationToken).ConfigureAwait(false);

        return new ChatwootInbox(
            inbox.GetProperty("timezone").GetString() ?? "UTC",
            inbox.GetProperty("working_hours_enabled").GetBoolean(),
            [.. inbox.GetProperty("working_hours").EnumerateArray().Select(ChatwootWorkingDay.Read)]);
    }

    /// <inheritdoc cref="ChatwootPhoneContacts.FindPhoneContactAsync"/>
    public Task<ChatwootPhoneContact?> FindPhoneContactAsync(string e164, CancellationToken cancellationToken) => phoneContacts.FindPhoneContactAsync(e164, cancellationToken);

    /// <inheritdoc cref="ChatwootPhoneContacts.CreatePhoneContactAsync"/>
    public Task<ChatwootPhoneContact> CreatePhoneContactAsync(string name, string? e164, CancellationToken cancellationToken) => phoneContacts.CreatePhoneContactAsync(name, e164, cancellationToken);

    /// <inheritdoc cref="ChatwootPhoneContacts.GetSourceIdAsync"/>
    public Task<string?> GetContactSourceIdAsync(int contactId, CancellationToken cancellationToken) => phoneContacts.GetSourceIdAsync(contactId, cancellationToken);

    /// <inheritdoc cref="ChatwootNotes.FindNewestAsync"/>
    public Task<string?> FindNewestNoteAsync(int conversationId, string heading, CancellationToken cancellationToken) => notes.FindNewestAsync(conversationId, heading, cancellationToken);

    /// <inheritdoc cref="ChatwootPhoneContacts.AddContactToInboxAsync"/>
    public Task<string> AddContactToInboxAsync(int contactId, CancellationToken cancellationToken) => phoneContacts.AddContactToInboxAsync(contactId, cancellationToken);

    /// <inheritdoc cref="ChatwootPhoneContacts.FindInboxConversationAsync"/>
    public Task<int?> FindInboxConversationAsync(int contactId, CancellationToken cancellationToken) => phoneContacts.FindInboxConversationAsync(contactId, cancellationToken);

    /// <inheritdoc cref="ChatwootPhoneContacts.CreateConversationAsync"/>
    public Task<ChatwootCreatedConversation> CreateConversationAsync(int contactId, string sourceId, CancellationToken cancellationToken) => phoneContacts.CreateConversationAsync(contactId, sourceId, cancellationToken);

    /// <inheritdoc cref="ChatwootPhoneContacts.ResolveConversationAsync"/>
    public Task ResolveConversationAsync(int conversationId, CancellationToken cancellationToken) => phoneContacts.ResolveConversationAsync(conversationId, cancellationToken);

    /// <summary>
    /// Whether a conversation already holds a note: one whose <c>source_id</c> is
    /// <paramref name="sourceId"/>, or whose text holds <paramref name="marker"/>. Reads newest
    /// first, a page at a time, and stops at the first page that reaches back past
    /// <paramref name="notBefore"/>.
    /// </summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="sourceId">The note's source id.</param>
    /// <param name="marker">A line only that note has.</param>
    /// <param name="notBefore">The note cannot be older than this, so older messages are not read.</param>
    /// <param name="cancellationToken">Cancels the calls.</param>
    /// <returns>Whether it is there.</returns>
    /// <exception cref="ChatwootException">The conversation has more pages than the stop allows.</exception>
    public async Task<bool> HasNoteAsync(
        int conversationId, string sourceId, string marker, DateTimeOffset notBefore, CancellationToken cancellationToken)
    {
        int? before = null;

        for (var page = 0; page < MaxMessagePages; page++)
        {
            var url = $"{ConversationUrl(conversationId)}/messages"
                + (before is { } oldest ? string.Create(CultureInfo.InvariantCulture, $"?before={oldest}") : string.Empty);

            var messages = (await api.GetAsServiceAsync(url, cancellationToken).ConfigureAwait(false))
                .GetProperty("payload").EnumerateArray().ToList();

            if (messages.Any(m => TextOf(m, "source_id") == sourceId || (TextOf(m, "content")?.Contains(marker, StringComparison.Ordinal) ?? false)))
            {
                return true;
            }

            if (messages.Count < ChatwootApi.MessagePageSize
                || messages.Min(m => m.GetProperty("created_at").GetInt64()) < notBefore.ToUnixTimeSeconds())
            {
                return false;
            }

            before = messages.Min(m => m.GetProperty("id").GetInt32());
        }

        throw new ChatwootException($"Conversation {conversationId} has more than {MaxMessagePages} pages of messages.");
    }

    /// <summary>
    /// Whether Chatwoot's message search finds a note in the inbox that holds
    /// <paramref name="marker"/>, private notes included. One request, but the search can miss: an
    /// index lag, or a note older than its horizon. <see cref="HasNoteAsync"/> is the sure check.
    /// </summary>
    /// <param name="marker">A line only that note has.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Whether it is there.</returns>
    public async Task<bool> HasCallNoteAsync(string marker, CancellationToken cancellationToken)
    {
        var found = await api.GetAsServiceAsync($"{Account}/search/messages?q={Uri.EscapeDataString(marker)}", cancellationToken)
            .ConfigureAwait(false);

        return found.GetProperty("payload").GetProperty("messages").EnumerateArray()
            .Any(m => m.GetProperty("inbox_id").GetInt32() == Settings.InboxId
                && (TextOf(m, "content")?.Contains(marker, StringComparison.Ordinal) ?? false));
    }

    /// <summary>Posts a private note, which only staff see, as the bot.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="content">The note.</param>
    /// <param name="sourceId">The id <see cref="HasNoteAsync"/> finds it by, or <see langword="null"/> for a note nobody looks up.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public Task PostNoteAsync(int conversationId, string content, string? sourceId, CancellationToken cancellationToken)
        => lines.PostNoteAsync(conversationId, content, sourceId, cancellationToken);

    private static ChatwootTeam ReadTeam(JsonElement team) => new(
        team.GetProperty("id").GetInt32(),
        team.GetProperty("name").GetString() ?? string.Empty,
        team.GetProperty("description").GetString() ?? string.Empty);

    private static string? TextOf(JsonElement message, string name)
        => message.TryGetProperty(name, out var value) && value.ValueKind == JsonValueKind.String ? value.GetString() : null;

    private string ConversationUrl(int conversationId) => api.ConversationUrl(conversationId);

    private string ContactUrl(string sourceId)
        => $"{Settings.BaseUrl.TrimEnd('/')}/public/api/v1/inboxes/{Settings.InboxIdentifier}/contacts/{Uri.EscapeDataString(sourceId)}";

    /// <summary>Chatwoot answers a refused change with <c>422</c> and <c>{"message": …}</c>.</summary>
    private async Task<ChatwootContactUpdate> UpdateContactAsync(int contactId, JsonObject body, CancellationToken cancellationToken)
    {
        using var response = await api.SendAsync(
                HttpMethod.Patch,
                string.Create(CultureInfo.InvariantCulture, $"{Account}/contacts/{contactId}"),
                body,
                cancellationToken,
                Settings.ServiceToken)
            .ConfigureAwait(false);

        if (response.StatusCode == HttpStatusCode.UnprocessableEntity)
        {
            var refused = await response.Content.ReadFromJsonAsync<JsonElement>(cancellationToken).ConfigureAwait(false);

            return new ChatwootContactUpdate(refused.GetProperty("message").GetString() ?? "refused");
        }

        await ChatwootApi.EnsureSuccessAsync(response, cancellationToken).ConfigureAwait(false);

        return ChatwootContactUpdate.Saved;
    }
}
