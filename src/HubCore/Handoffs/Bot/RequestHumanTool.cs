using HubCore.Calls;
using HubCore.Desk;

namespace HubCore.Handoffs.Bot;

/// <summary>
/// Hands the chat of the turn under way to the team in the Desk. A person from the team takes the chat over and types
/// in it; nobody calls back.
/// </summary>
internal sealed partial class RequestHumanTool(
    DeskConversations conversations,
    DeskLines lines,
    DeskContacts contacts,
    ListContactFieldsTool contactFields,
    BusinessHoursTool hours,
    PhoneLookups lookups,
    ILogger<RequestHumanTool> logger)
{
    /// <summary>What the model is told on a chat Chatwoot does not hold, such as a signed-in thread.</summary>
    public const string NotAChatwootChat = "A person cannot be reached from this chat.";

    /// <summary>Hands the chat to the team.</summary>
    /// <param name="conversationId">The chat, as AgentCore names it to the binding.</param>
    /// <param name="request">What the model passed.</param>
    /// <param name="cancellationToken">Cancels the handoff.</param>
    /// <returns>One sentence for the model to pass on, with the Chatwoot display id as the code.</returns>
    public async Task<RequestHumanAnswer> AskAsync(string conversationId, HumanRequest request, CancellationToken cancellationToken)
    {
        ArgumentException.ThrowIfNullOrEmpty(conversationId);
        ArgumentNullException.ThrowIfNull(request);

        if (ChatwootIds.Read(await lookups.CustomOfAsync(conversationId, cancellationToken).ConfigureAwait(false)) is not { } ids)
        {
            return new RequestHumanAnswer(NotAChatwootChat);
        }

        var code = ids.ConversationId;
        var contactId = DeskConversations.ContactOf(await conversations.GetAsync(code, cancellationToken).ConfigureAwait(false));

        if (request.TeamId is > 0 and var teamId)
        {
            await TryAsync("assigning the team", () => conversations.AssignTeamAsync(code, teamId, cancellationToken)).ConfigureAwait(false);
        }

        await SetFieldsAsync(contactId, request.ContactFields, cancellationToken).ConfigureAwait(false);

        // The bot opens the chat before it writes the note: the Desk sounds for a message in an open chat, never in a pending one.
        await conversations.HandToStaffAsync(code, cancellationToken).ConfigureAwait(false);

        await TryAsync("posting the note", () => lines.PostNoteAsync(code, HandoffNote.ForChat(request.Summary), sourceId: null, cancellationToken))
            .ConfigureAwait(false);

        return new RequestHumanAnswer(await PromiseAsync(code, cancellationToken).ConfigureAwait(false));
    }

    /// <summary>Saves the fields the chat answered, leaving out any key Chatwoot does not define.</summary>
    private async Task SetFieldsAsync(int contactId, IReadOnlyDictionary<string, string>? values, CancellationToken cancellationToken)
    {
        if (values is null || !values.Values.Any(v => !string.IsNullOrWhiteSpace(v)))
        {
            return;
        }

        await TryAsync(
            "saving the contact fields",
            async () =>
            {
                var defined = (await contactFields.ListAsync(cancellationToken).ConfigureAwait(false)).Fields.Select(f => f.Key).ToHashSet();

                var kept = values
                    .Where(v => defined.Contains(v.Key) && !string.IsNullOrWhiteSpace(v.Value))
                    .ToDictionary(v => v.Key, v => v.Value.Trim());

                if (kept.Count > 0
                    && await contacts.UpdateAttributesAsync(contactId, kept, cancellationToken).ConfigureAwait(false) is { Refusal: { } refusal })
                {
                    LogFieldsRefused(contactId, refusal);
                }
            }).ConfigureAwait(false);
    }

    /// <summary>A step the handoff goes on without: the status matters more.</summary>
    private async Task TryAsync(string step, Func<Task> work)
    {
        try
        {
            await work().ConfigureAwait(false);
        }
        catch (HttpRequestException failure)
        {
            LogStepSkipped(failure, step);
        }
    }

    /// <summary>What the visitor is told: a person replies here, and when, if the office is closed.</summary>
    private async Task<string> PromiseAsync(int code, CancellationToken cancellationToken)
    {
        var reply = "A person from our team will reply here in this chat";

        BusinessHoursAnswer? office = null;
        await TryAsync("reading the office hours", async () => office = await hours.ReadAsync(cancellationToken).ConfigureAwait(false)).ConfigureAwait(false);

        return office is { Open: false } closed
            ? $"The office is closed now. {reply} when it opens, {closed.NextOpening ?? "on the next working day"}. Your code is {code}."
            : $"{reply}. Your code is {code}.";
    }

    [LoggerMessage(Level = LogLevel.Warning, Message = "Chatwoot refused the fields on contact {ContactId}: {Refusal}")]
    private partial void LogFieldsRefused(int contactId, string refusal);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Handoff went on without {Step}.")]
    private partial void LogStepSkipped(Exception failure, string step);
}
