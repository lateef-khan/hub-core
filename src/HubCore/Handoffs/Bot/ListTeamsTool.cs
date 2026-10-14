using HubCore.Desk;

using Microsoft.Extensions.Caching.Hybrid;

namespace HubCore.Handoffs.Bot;

/// <summary>Lists the Desk teams a handoff can go to. The list is kept for <see cref="Lifetime"/>.</summary>
internal sealed class ListTeamsTool(DeskTeams teams, HybridCache cache)
{
    /// <summary>How long the list is kept.</summary>
    public static readonly TimeSpan Lifetime = TimeSpan.FromMinutes(5);

    private const string Key = "hub:desk:teams";

    private static readonly HybridCacheEntryOptions Keep = new() { Expiration = Lifetime, LocalCacheExpiration = Lifetime };

    /// <summary>Lists the teams.</summary>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>Every team.</returns>
    public async Task<ListTeamsAnswer> ListAsync(CancellationToken cancellationToken)
        => await cache
            .GetOrCreateAsync(
                Key,
                teams,
                static async (desk, token) => new ListTeamsAnswer(await desk.ListAsync(token).ConfigureAwait(false)),
                Keep,
                cancellationToken: cancellationToken)
            .ConfigureAwait(false);
}
