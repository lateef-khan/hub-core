using HubCore;
using HubCore.Threads;

namespace Microsoft.AspNetCore.Builder;

/// <summary>The door in front of the Responses endpoint.</summary>
public static class ThreadSessionApplicationBuilderExtensions
{
    /// <summary>
    /// Lets a turn continue a thread the caller owns, and refuses one that names anybody else's.
    /// </summary>
    /// <param name="app">The application to add the door to. Add it after the token check.</param>
    /// <param name="pattern">The route to guard, or <see langword="null"/> for the signed-in Responses route, <c>/v1/chat/responses</c>.</param>
    /// <returns>The same application.</returns>
    public static IApplicationBuilder UseThreadSessions(this IApplicationBuilder app, string? pattern = null)
    {
        ArgumentNullException.ThrowIfNull(app);

        pattern ??= HubRoutes.ChatResponsesPattern;
        ArgumentException.ThrowIfNullOrEmpty(pattern);

        return app.UseMiddleware<ThreadSessionMiddleware>(pattern);
    }
}
