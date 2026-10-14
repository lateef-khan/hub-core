using AgentCore.AspNetCore.Endpoints;

using HubCore.Desk;

using Microsoft.Extensions.Options;

namespace HubCore.PublicChat;

/// <summary>Maps the AG-UI route the widget posts to.</summary>
internal static class PublicChatEndpointExtensions
{
    /// <summary>Maps the unauthenticated AG-UI chat endpoint, which only a Desk turn may use, or nothing when the route is disabled.</summary>
    /// <param name="endpoints">The route builder to map on.</param>
    /// <returns>The same route builder.</returns>
    public static IEndpointRouteBuilder MapPublicChat(this IEndpointRouteBuilder endpoints)
    {
        var settings = endpoints.ServiceProvider.GetRequiredService<IOptions<PublicChatOptions>>().Value;

        if (settings.Enabled)
        {
            endpoints.MapAgUi(settings.Pattern)
                .AddEndpointFilter(OnlyTheOneEntry(settings.Entry))
                .AddEndpointFilter(new ChatwootTurnFilter());
        }

        return endpoints;
    }

    /// <summary>
    /// The public route carries <c>{entry}</c> because AgentCore asks for it, but a stranger may
    /// reach only the one entry this host serves. Any other name is refused before AgentCore
    /// sees it, so a private entry added later stays private.
    /// </summary>
    private static Func<EndpointFilterInvocationContext, EndpointFilterDelegate, ValueTask<object?>> OnlyTheOneEntry(string allowed)
        => (context, next) =>
        {
            var entry = context.HttpContext.Request.RouteValues[ResponsesEndpointRouteBuilderExtensions.EntryRouteParameter];

            return string.Equals(entry as string, allowed, StringComparison.Ordinal)
                ? next(context)
                : ValueTask.FromResult<object?>(Results.NotFound());
        };
}
