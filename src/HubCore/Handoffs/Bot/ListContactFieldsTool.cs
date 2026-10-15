using HubCore.Desk;

using Microsoft.Extensions.Caching.Hybrid;

namespace HubCore.Handoffs.Bot;

/// <summary>
/// Lists the custom fields a Desk contact can carry. The list is kept for <see cref="Lifetime"/>.
/// </summary>
internal sealed class ListContactFieldsTool(DeskContactFields fields, HybridCache cache)
{
    /// <summary>How long the list is kept.</summary>
    public static readonly TimeSpan Lifetime = TimeSpan.FromMinutes(5);

    private const string Key = "hub:desk:contact-fields";

    private static readonly HybridCacheEntryOptions Keep = new() { Expiration = Lifetime, LocalCacheExpiration = Lifetime };

    /// <summary>Lists the fields.</summary>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>Every contact field.</returns>
    public async Task<ListContactFieldsAnswer> ListAsync(CancellationToken cancellationToken)
        => await cache
            .GetOrCreateAsync(
                Key,
                fields,
                static async (desk, token) => new ListContactFieldsAnswer(await desk.ListAsync(token).ConfigureAwait(false)),
                Keep,
                cancellationToken: cancellationToken)
            .ConfigureAwait(false);
}
