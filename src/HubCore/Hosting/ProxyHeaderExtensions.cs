using HubCore.Builder;
using HubCore.Hosting;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.HttpOverrides;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Teaches the host to read the caller's address from the proxy's header.</summary>
public static class ProxyHeaderServiceCollectionExtensions
{
    /// <summary>
    /// Binds <see cref="ProxyHeaderOptions"/> from <see cref="ProxyHeaderOptions.SectionName"/> and configures the
    /// forwarded-headers middleware. Startup fails when the section is enabled and names no header.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddProxyHeaders(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature("ProxyHeaders"))
        {
            return builder;
        }

        builder.Services.AddOptions<ProxyHeaderOptions>()
            .Bind(builder.Configuration.GetSection(ProxyHeaderOptions.SectionName))
            .Validate(
                options => options.IsValid,
                $"{ProxyHeaderOptions.SectionName}:ClientIpHeader must name a header when {ProxyHeaderOptions.SectionName}:Enabled is true.")
            .ValidateOnStart();

        builder.Services.AddOptions<ForwardedHeadersOptions>()
            .Configure<IOptions<ProxyHeaderOptions>>((forwarded, proxy) =>
            {
                forwarded.ForwardedHeaders = ForwardedHeaders.XForwardedFor | ForwardedHeaders.XForwardedProto;

                if (proxy.Value.Enabled)
                {
                    forwarded.ForwardedForHeaderName = proxy.Value.ClientIpHeader!;
                }

                // One hop. The header names the caller, not a chain, so there is nothing to walk.
                forwarded.ForwardLimit = 1;

                // Cleared, and this is the whole reason the feature is opt-in. The middleware
                // otherwise ignores the header unless the immediate peer is on this list, and a
                // platform proxy has no address worth pinning: it is internal and it moves. Emptying
                // the list means "believe the header", which is only true when the proxy is the only way in.
                forwarded.KnownProxies.Clear();
                forwarded.KnownIPNetworks.Clear();
            });

        return builder;
    }
}
