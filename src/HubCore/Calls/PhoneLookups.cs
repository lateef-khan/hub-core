using System.Collections.Concurrent;
using System.Text.Json;

using AgentCore.Application.Ports;

namespace HubCore.Calls;

/// <summary>
/// The Chatwoot lookups of calls that are already answered. A call is answered before its thread is found, so anything
/// that reads the thread's ids off a conversation reads through <see cref="CustomOfAsync"/>, which waits for the call's
/// lookup while it still runs.
/// </summary>
internal sealed class PhoneLookups(IConversations conversations, TimeProvider time)
{
    /// <summary>
    /// How long one lookup may take. The call's first line waits for it, and AgentCore gives up on a notice after 30 s.
    /// </summary>
    public static readonly TimeSpan Limit = TimeSpan.FromSeconds(20);

    /// <summary>
    /// How long a lookup is kept for its call's runs. No call lasts that long, and a call that never started raises no
    /// notice that could forget it.
    /// </summary>
    public static readonly TimeSpan Kept = TimeSpan.FromHours(12);

    private readonly ConcurrentDictionary<string, (Task<string?> Lookup, DateTimeOffset StartedAt)> _lookups = new(StringComparer.Ordinal);

    /// <summary>Starts the lookup of the call on <paramref name="conversationId"/>.</summary>
    /// <param name="conversationId">The call's conversation.</param>
    /// <param name="lookUp">Finds the thread and writes its ids onto the conversation; returns the call's brief.</param>
    /// <returns>The brief, once the lookup is done.</returns>
    public Task<string?> Start(string conversationId, Func<CancellationToken, Task<string?>> lookUp)
    {
        ArgumentException.ThrowIfNullOrEmpty(conversationId);
        
        ArgumentNullException.ThrowIfNull(lookUp);

        var now = time.GetUtcNow();
        foreach (var kept in _lookups)
        {
            if (now - kept.Value.StartedAt > Kept)
            {
                _ = _lookups.TryRemove(kept);
            }
        }

        var lookup = Task.Run(async () =>
        {
            using var limit = new CancellationTokenSource(Limit);
            return await lookUp(limit.Token).ConfigureAwait(false);
        });

        _lookups[conversationId] = (lookup, now);
        return lookup;
    }

    /// <summary>Gets the brief of the call on <paramref name="conversationId"/>, without waiting for its lookup.</summary>
    /// <returns>The brief, or <see langword="null"/> while the lookup runs, when it failed, or when it found none.</returns>
    public string? BriefOf(string conversationId)
        => _lookups.TryGetValue(conversationId, out var kept) && kept.Lookup is { IsCompletedSuccessfully: true, Result: { Length: > 0 } brief }
            ? brief
            : null;

    /// <summary>Waits for the lookup of the call on <paramref name="conversationId"/>, when one runs, then gets its brief.</summary>
    /// <param name="conversationId">The conversation.</param>
    /// <param name="cancellationToken">Stops the wait.</param>
    /// <returns>The brief, or <see langword="null"/> for none.</returns>
    public async Task<string?> BriefAsync(string conversationId, CancellationToken cancellationToken)
    {
        await WhenDoneAsync(conversationId, cancellationToken).ConfigureAwait(false);
        return BriefOf(conversationId);
    }

    /// <summary>Reads a conversation's custom fields once its call's lookup wrote whatever Chatwoot ids it will get.</summary>
    /// <param name="conversationId">The conversation, a call's or a chat's.</param>
    /// <param name="cancellationToken">Stops the wait and the read.</param>
    /// <returns>The fields, or <see langword="null"/> when the store holds no such conversation.</returns>
    public async Task<JsonElement?> CustomOfAsync(string conversationId, CancellationToken cancellationToken)
    {
        ArgumentException.ThrowIfNullOrEmpty(conversationId);

        await WhenDoneAsync(conversationId, cancellationToken).ConfigureAwait(false);
        return (await conversations.GetAsync(conversationId, cancellationToken).ConfigureAwait(false))?.Custom;
    }

    private async Task WhenDoneAsync(string conversationId, CancellationToken cancellationToken)
    {
        if (!_lookups.TryGetValue(conversationId, out var kept))
        {
            return;
        }

        try
        {
            _ = await kept.Lookup.WaitAsync(cancellationToken).ConfigureAwait(false);
        }
        catch (Exception) when (!cancellationToken.IsCancellationRequested)
        {
            // A Chatwoot fault leaves the conversation with no Chatwoot ids, and the call goes on (owner ruling, 2026-10-05).
        }
    }
}
