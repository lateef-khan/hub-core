using Microsoft.Extensions.Caching.Hybrid;
using Microsoft.Extensions.DependencyInjection;

using ZiggyCreatures.Caching.Fusion;

namespace HubCore.TestKit;

/// <summary>A fresh in-memory <see cref="HybridCache"/>, built the way the host builds its own.</summary>
public static class TestHybridCache
{
    /// <summary>Builds the cache.</summary>
    public static HybridCache Create()
        => new ServiceCollection()
            .AddFusionCache()
            .AsHybridCache()
            .Services
            .BuildServiceProvider()
            .GetRequiredService<HybridCache>();
}
