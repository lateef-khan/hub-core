using HubCore.Hosting;

using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;

namespace Microsoft.AspNetCore.Builder;

/// <summary>Puts the forwarded-headers middleware in the pipeline, when it is turned on.</summary>
public static class ProxyHeaderApplicationBuilderExtensions
{
    /// <summary>
    /// Rewrites <c>RemoteIpAddress</c> and the scheme from the proxy's headers when
    /// <see cref="ProxyHeaderOptions.Enabled"/> is set.
    /// </summary>
    /// <param name="app">The application.</param>
    /// <returns>The same application.</returns>
    public static IApplicationBuilder UseProxyHeaders(this IApplicationBuilder app)
    {
        ArgumentNullException.ThrowIfNull(app);

        var settings = app.ApplicationServices.GetRequiredService<IOptions<ProxyHeaderOptions>>().Value;

        if (settings.Enabled)
        {
            app.UseForwardedHeaders();
        }

        return app;
    }
}
