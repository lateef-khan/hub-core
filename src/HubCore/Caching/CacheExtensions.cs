using HubCore.Builder;

using Microsoft.Extensions.Caching.Memory;
using Microsoft.Extensions.Caching.StackExchangeRedis;

using ZiggyCreatures.Caching.Fusion;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>
/// Registers the one cache this host runs on.
/// </summary>
public static class CacheExtensions
{
    /// <summary>The configuration key of the Redis connection string of the second level. Without it the cache is in-memory only.</summary>
    public const string RedisSetting = "Cache:Redis";

    private const int MemoryEntryLimit = 10_000;

    /// <summary>
    /// Registers a <c>HybridCache</c>: in memory, and backed by Redis when <see cref="RedisSetting"/> is set.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddCache(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature("Cache"))
        {
            return builder;
        }

        var memoryCache = new MemoryCache(new MemoryCacheOptions { SizeLimit = MemoryEntryLimit });

        var fusionCache = builder.Services.AddFusionCache()
            .WithMemoryCache(memoryCache)
            .WithDefaultEntryOptions(options => options.SetSize(1));

        if (builder.Configuration[RedisSetting] is { Length: > 0 } redis)
        {
            fusionCache.WithDistributedCache(new RedisCache(new RedisCacheOptions { Configuration = redis }));
        }

        fusionCache.AsHybridCache();

        return builder;
    }
}
