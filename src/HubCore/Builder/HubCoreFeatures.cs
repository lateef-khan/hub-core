using Microsoft.AspNetCore.Routing;

namespace HubCore.Builder;

/// <summary>
/// What a feature's <c>Add…</c> method calls on the builder: claim the feature once, name the ports it
/// needs, and hand over its routes for <c>MapHubCore</c>.
/// </summary>
internal static class HubCoreFeatures
{
    /// <summary>Claims a feature.</summary>
    /// <returns><see langword="false"/> when the feature was already added, so the caller registers nothing twice.</returns>
    public static bool TryAddFeature(this IHubCoreBuilder builder, string feature)
    {
        ArgumentNullException.ThrowIfNull(builder);

        return HubCoreRegistry.Of(builder.Services).AddFeature(feature);
    }

    /// <summary>Names a port the feature cannot run without; the host then stops at startup when none is registered.</summary>
    public static IHubCoreBuilder RequirePort<TPort>(this IHubCoreBuilder builder, string feature)
        where TPort : class
    {
        ArgumentNullException.ThrowIfNull(builder);

        HubCoreRegistry.Of(builder.Services).RequirePort(feature, typeof(TPort));
        return builder;
    }

    /// <summary>Whether a feature has been added, in any order of the <c>Add…</c> calls.</summary>
    public static bool HasFeature(this IHubCoreBuilder builder, string feature)
    {
        ArgumentNullException.ThrowIfNull(builder);

        return HubCoreRegistry.Of(builder.Services).HasFeature(feature);
    }

    /// <summary>
    /// Names a port the feature needs only when <paramref name="whenFeature"/> is also added. The check runs at startup,
    /// so the order of the <c>Add…</c> calls does not matter.
    /// </summary>
    public static IHubCoreBuilder RequirePort<TPort>(this IHubCoreBuilder builder, string feature, string whenFeature)
        where TPort : class
    {
        ArgumentNullException.ThrowIfNull(builder);
        ArgumentException.ThrowIfNullOrWhiteSpace(whenFeature);

        HubCoreRegistry.Of(builder.Services).RequirePort(feature, typeof(TPort), whenFeature);
        return builder;
    }

    /// <summary>Hands over routes that <c>MapHubCore</c> maps, in the order they were added.</summary>
    public static IHubCoreBuilder MapRoutes(this IHubCoreBuilder builder, Action<IEndpointRouteBuilder> map)
    {
        ArgumentNullException.ThrowIfNull(builder);

        HubCoreRegistry.Of(builder.Services).MapRoutes(map);
        return builder;
    }
}
