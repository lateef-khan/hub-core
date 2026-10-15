using System.Text.Json.Nodes;

using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;

namespace HubCore.Desk;

/// <summary>
/// Labels and custom fields on Desk conversations, and the search over them. Chatwoot replaces the whole list on each
/// write, so each change reads the list first and keeps what staff set.
/// </summary>
internal sealed class DeskTags(
    [FromKeyedServices(DeskIdentities.Bot)] ChatwootClient bot,
    [FromKeyedServices(DeskIdentities.Service)] ChatwootClient service)
{
    /// <summary>Adds one label to a conversation, as the bot. The label need not be defined.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="label">The label, in lowercase.</param>
    /// <param name="cancellationToken">Cancels the calls.</param>
    public async Task AddLabelAsync(int conversationId, string label, CancellationToken cancellationToken)
    {
        var labels = await bot.ConversationLabels.ListAsync(conversationId, cancellationToken).ConfigureAwait(false);

        if (!labels.Contains(label))
        {
            await bot.ConversationLabels
                .AddAsync(conversationId, new AddLabelsRequest { Labels = [.. labels, label] }, cancellationToken)
                .ConfigureAwait(false);
        }
    }

    /// <summary>
    /// Sets one custom field on a conversation, as the bot. Chatwoot keeps the value only when the field is defined for
    /// conversations.
    /// </summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="key">The field's key.</param>
    /// <param name="value">The value.</param>
    /// <param name="cancellationToken">Cancels the calls.</param>
    public async Task SetFieldAsync(int conversationId, string key, string value, CancellationToken cancellationToken)
    {
        var shown = await bot.Conversations.GetAsync(conversationId, cancellationToken).ConfigureAwait(false);

        var fields = shown.CustomAttributes is { } kept ? (JsonObject)kept.DeepClone() : [];

        fields[key] = value;

        await bot.Conversations
            .UpdateCustomAttributesAsync(conversationId, new UpdateCustomAttributesRequest { CustomAttributes = fields }, cancellationToken)
            .ConfigureAwait(false);
    }

    /// <summary>
    /// The conversations whose custom field <paramref name="key"/> is exactly <paramref name="value"/> and that carry
    /// <paramref name="label"/>, as the service user: the bot cannot search.
    /// </summary>
    /// <param name="key">The custom field's key.</param>
    /// <param name="value">The value to match.</param>
    /// <param name="label">The label to match.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The display ids of the first page; empty when none match.</returns>
    public async Task<IReadOnlyList<int>> FindAsync(string key, string value, string label, CancellationToken cancellationToken)
    {
        var request = new ConversationFilterRequest
        {
            Payload =
            [
                new FilterCondition { AttributeKey = key, FilterOperator = "equal_to", Values = [value], QueryOperator = "and" },
                new FilterCondition { AttributeKey = "labels", FilterOperator = "equal_to", Values = [label], QueryOperator = null },
            ],
        };

        var found = await service.Conversations.FilterAsync(request, page: 1, cancellationToken).ConfigureAwait(false);

        return [.. found.Items.Select(c => c.Id)];
    }
}
