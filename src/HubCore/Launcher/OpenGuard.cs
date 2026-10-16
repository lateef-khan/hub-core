using HubCore.Caching;

using Microsoft.Extensions.Caching.Hybrid;

namespace HubCore.Launcher;

/// <summary>
/// Stops a sign-in loop on <c>/v1/hub/{app}/open</c>. Chatwoot allows five one-time links per user in five minutes, and
/// an app's login page that sends a signed-out visitor back here would burn them all if a link kept failing.
/// </summary>
internal sealed class OpenGuard(HybridCache cache, TimeProvider clock)
{
    /// <summary>How many opens one Person may make of one app inside <see cref="Window"/>.</summary>
    public const int Allowed = 3;

    /// <summary>How long an open counts against <see cref="Allowed"/>.</summary>
    public static readonly TimeSpan Window = TimeSpan.FromSeconds(60);

    private static readonly HybridCacheEntryOptions Keep = new()
    {
        Expiration = Window,
        LocalCacheExpiration = Window,
    };

    /// <summary>Counts an open, unless the Person has already made <see cref="Allowed"/> of this app inside the window.</summary>
    /// <param name="personId">The Person.</param>
    /// <param name="app">The app they open.</param>
    /// <param name="cancellationToken">Cancels the check.</param>
    /// <returns><see langword="true"/> when the open may go on; <see langword="false"/> when it is the one too many.</returns>
    public async ValueTask<bool> TryOpenAsync(string personId, string app, CancellationToken cancellationToken)
    {
        var key = $"hub:open:{personId}:{app}";
        var now = clock.GetUtcNow().ToUnixTimeMilliseconds();
        var since = now - (long)Window.TotalMilliseconds;

        var recent = ((await cache.PeekAsync<OpenLog>(key, cancellationToken).ConfigureAwait(false))?.At ?? [])
            .Where(at => at > since)
            .ToArray();

        if (recent.Length >= Allowed)
        {
            return false;
        }

        await cache.SetAsync(key, new OpenLog([.. recent, now]), Keep, cancellationToken: cancellationToken).ConfigureAwait(false);

        return true;
    }

    /// <summary>When each open of the window happened, as Unix milliseconds.</summary>
    /// <param name="At">The times.</param>
    internal sealed record OpenLog(long[] At);
}
