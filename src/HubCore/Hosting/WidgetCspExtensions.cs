using HubCore.Hosting;

using Microsoft.Extensions.Configuration;

namespace Microsoft.AspNetCore.Builder;

/// <summary>Says which pages may put the chat UI in a frame.</summary>
public static class WidgetCspExtensions
{
    /// <summary>
    /// Writes <c>Content-Security-Policy: frame-ancestors</c> on every response under
    /// <see cref="WidgetCspOptions.Path"/>. The origins come from <see cref="WidgetCspOptions.AllowedOrigins"/>.
    /// </summary>
    /// <param name="app">The application.</param>
    /// <param name="configuration">Where <see cref="WidgetCspOptions.SectionName"/> is read from.</param>
    /// <returns>The same application.</returns>
    public static IApplicationBuilder UseWidgetFrameAncestors(
        this IApplicationBuilder app,
        IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(app);

        ArgumentNullException.ThrowIfNull(configuration);

        var options = configuration.GetSection(WidgetCspOptions.SectionName).Get<WidgetCspOptions>() ?? new WidgetCspOptions();

        var frameAncestors = options.AllowedOrigins is { Length: > 0 }
            ? $"'self' {string.Join(' ', options.AllowedOrigins)}"
            : "'self'";

        return app.Use(async (context, next) =>
        {
            if (context.Request.Path.StartsWithSegments(options.Path))
            {
                context.Response.Headers.ContentSecurityPolicy = $"frame-ancestors {frameAncestors}";
            }

            await next();
        });
    }
}
