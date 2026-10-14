using HubCore.Desk;

namespace Microsoft.AspNetCore.Builder;

/// <summary>Puts the Desk turn in the pipeline.</summary>
public static class ChatwootTurnDoor
{
    /// <summary>
    /// Lets a public turn run only on the Visitor's own Desk conversation while the Agent has it, and posts the
    /// Agent's answer into the Desk. Needs <c>AddDesk</c>.
    /// </summary>
    /// <param name="app">The pipeline. Add the door after the token check.</param>
    /// <param name="pattern">The public turn route's path.</param>
    /// <returns>The same pipeline.</returns>
    public static IApplicationBuilder UseChatwootTurn(this IApplicationBuilder app, string pattern)
    {
        ArgumentNullException.ThrowIfNull(app);
        ArgumentException.ThrowIfNullOrEmpty(pattern);

        return app.UseMiddleware<ChatwootTurnMiddleware>(pattern);
    }
}
