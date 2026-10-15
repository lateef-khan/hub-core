using System.Net;

using HubCore.Chatwoot;

using Microsoft.Extensions.Options;

namespace HubCore.Desk;

/// <summary>Reads a Visitor's conversation as the Visitor sees it: no private notes.</summary>
internal sealed class VisitorMessages(
    [FromKeyedServices(DeskIdentities.Bot)] ChatwootClient bot,
    IOptions<DeskOptions> options)
{
    /// <summary>How many messages the Desk puts on one page.</summary>
    public const int PageSize = 20;

    /// <summary>One page of the conversation.</summary>
    /// <param name="visitorKey">The Visitor's key: their contact key in the inbox.</param>
    /// <param name="conversationId">The Desk conversation's display id.</param>
    /// <param name="before">Only messages older than this message id; <see langword="null"/> for the newest page.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The page, oldest first, or <see langword="null"/> when the conversation is not this Visitor's.</returns>
    public async Task<IReadOnlyList<DeskMessage>?> ListAsync(string visitorKey, int conversationId, int? before, CancellationToken cancellationToken)
    {
        try
        {
            var page = await bot.Public.Messages
                .ListAsync(options.Value.InboxIdentifier, visitorKey, conversationId, before, cancellationToken)
                .ConfigureAwait(false);

            return [.. page.Select(DeskMessage.Of)];
        }
        catch (ChatwootApiException refusal) when (refusal.StatusCode == HttpStatusCode.NotFound)
        {
            return null;
        }
    }
}
