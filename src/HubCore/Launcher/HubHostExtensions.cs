using HubCore.Launcher;

using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Options;

namespace Microsoft.AspNetCore.Builder;

/// <summary>
/// Keeps the Launcher page, the root route that opens it, and <see cref="HubOptions.HubOnlyPages"/> on
/// <see cref="HubOptions.Host"/> alone, and sets the <c>frame-ancestors</c> those pages carry instead of the widget's:
/// the Launcher may never be framed, and the other pages only by their own origin. The staff chat keeps the value
/// <see cref="WidgetCspExtensions.UseWidgetFrameAncestors"/> put there, since the public bubble frames it.
/// </summary>
public static class HubHostExtensions
{
    /// <summary>
    /// Answers 404 for a request whose last path segment is the Launcher page's file or one of
    /// <see cref="HubOptions.HubOnlyPages"/>, on any host other than <see cref="HubOptions.Host"/>. Matching on the last
    /// segment, rather than the whole path, means a repeated or trailing <c>/</c> cannot slip the same file past this
    /// check under a different spelling. An empty <see cref="HubOptions.Host"/> serves these pages everywhere. Also sets
    /// the Content-Security-Policy of the root and the Launcher page to <c>frame-ancestors 'none'</c>, and of the other
    /// pages to <c>frame-ancestors 'self'</c>, whatever the widget's allowed origins. Put it after
    /// <c>UseWidgetFrameAncestors</c> and before the static files.
    /// </summary>
    /// <param name="app">The application.</param>
    /// <returns>The same application.</returns>
    public static IApplicationBuilder UseHubHost(this IApplicationBuilder app)
    {
        ArgumentNullException.ThrowIfNull(app);

        var hub = app.ApplicationServices.GetRequiredService<IOptions<HubOptions>>().Value;
        var hubPageFile = LastSegment(hub.HubPagePath);
        var otherPages = hub.HubOnlyPages.ToArray();

        return app.Use(async (context, next) =>
        {
            var path = context.Request.Path;
            var isHubPage = IsLastSegment(path, hubPageFile);
            var isOtherPage = otherPages.Any(page => IsLastSegment(path, page));

            if (!string.IsNullOrEmpty(hub.Host)
                && (isHubPage || isOtherPage)
                && !string.Equals(context.Request.Host.Host, hub.Host, StringComparison.OrdinalIgnoreCase))
            {
                context.Response.StatusCode = StatusCodes.Status404NotFound;
                return;
            }

            if (path.Value is "/" or "" || isHubPage)
            {
                context.Response.Headers.ContentSecurityPolicy = "frame-ancestors 'none'";
            }
            else if (isOtherPage)
            {
                context.Response.Headers.ContentSecurityPolicy = "frame-ancestors 'self'";
            }

            await next();
        });
    }

    /// <summary>
    /// Maps <c>/</c> to <see cref="HubOptions.HubPagePath"/>, on <see cref="HubOptions.Host"/> alone when it is set.
    /// Requests for <c>/</c> on any other host fall through, unmatched, to a 404. Map it last: it is a fallback.
    /// </summary>
    /// <param name="endpoints">The route builder of the host.</param>
    /// <returns>The same builder.</returns>
    public static IEndpointRouteBuilder MapHubPage(this IEndpointRouteBuilder endpoints)
    {
        ArgumentNullException.ThrowIfNull(endpoints);

        var hub = endpoints.ServiceProvider.GetRequiredService<IOptions<HubOptions>>().Value;

        var route = endpoints.MapFallbackToFile("/", hub.HubPagePath);

        if (!string.IsNullOrEmpty(hub.Host))
        {
            route.RequireHost(hub.Host);
        }

        return endpoints;
    }

    private static string LastSegment(string path)
        => path.Split('/', StringSplitOptions.RemoveEmptyEntries) is { Length: > 0 } segments ? segments[^1] : string.Empty;

    private static bool IsLastSegment(PathString path, string fileName)
        => fileName.Length > 0 && string.Equals(LastSegment(path.Value ?? string.Empty), fileName, StringComparison.OrdinalIgnoreCase);
}
