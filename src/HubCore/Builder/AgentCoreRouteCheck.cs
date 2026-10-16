using AgentCore.Application.Hooks.Gates;

using HubCore.PublicChat;

namespace HubCore.Builder;

/// <summary>
/// Stops the host when an AgentCore chat route is mapped anywhere but on Hub Core's own routes. Hub Core maps the
/// signed-in chat itself, behind the entry Agent picker and the thread owner checks; a second chat route, such as the
/// ones <c>MapAgentCoreHost</c> maps by default, names its entry in the URL, so any Person could run any entry on it and
/// continue another Person's thread. It also stops the host when a route Hub Core maps, the call route included, is
/// mapped a second time.
/// </summary>
/// <remarks>It reads the endpoints once the host's whole pipeline is built, so the order of the <c>Map…</c> calls does not matter.</remarks>
internal sealed class AgentCoreRouteCheck : IStartupFilter
{
    /// <summary>The feature name <c>AddThreads</c> claims.</summary>
    internal const string ThreadsFeature = "Threads";

    /// <summary>The feature name <c>AddPhone</c> claims.</summary>
    internal const string PhoneFeature = "Phone";

    /// <summary>The tag AgentCore puts on a route it runs turns on, and the property that says how requests reach it.</summary>
    private const string RouteTag = "AgentCore.AspNetCore.Endpoints.AgentCoreRouteMetadata";
    private const string TransportProperty = "Transport";

    public Action<IApplicationBuilder> Configure(Action<IApplicationBuilder> next)
        => app =>
        {
            next(app);
            Check(app.ApplicationServices);
        };

    /// <summary>Throws when an AgentCore chat route is not one of Hub Core's, or one of Hub Core's routes is mapped twice.</summary>
    /// <param name="services">The built host's services.</param>
    internal static void Check(IServiceProvider services)
    {
        if (services.GetService<EndpointDataSource>() is not { } endpoints)
        {
            return;
        }

        var allowed = new HashSet<string>(StringComparer.OrdinalIgnoreCase);

        if (services.GetService<HubCoreRegistry>()?.HasFeature(ThreadsFeature) == true)
        {
            allowed.Add(HubRoutes.ChatResponsesPattern);
            allowed.Add(HubRoutes.ChatAgUiPattern);
        }

        if (services.GetService<HubCoreRegistry>()?.HasFeature(PhoneFeature) == true)
        {
            allowed.Add(HubRoutes.PhoneCallPattern);
        }

        if (PublicChatRoute.Of(services) is { } publicRoute)
        {
            allowed.Add(publicRoute);
        }

        var chatRoutes = endpoints.Endpoints
            .OfType<RouteEndpoint>()
            .Where(endpoint => TransportOf(endpoint) is EntryTransport.Http or EntryTransport.AgUi)
            .Select(endpoint => endpoint.RoutePattern.RawText ?? endpoint.DisplayName ?? string.Empty)
            .ToList();

        var callRoutes = endpoints.Endpoints
            .OfType<RouteEndpoint>()
            .Where(endpoint => TransportOf(endpoint) is EntryTransport.Call)
            .Select(endpoint => endpoint.RoutePattern.RawText ?? endpoint.DisplayName ?? string.Empty)
            .ToList();

        var problems = chatRoutes
            .Where(route => !allowed.Contains(route))
            .Distinct(StringComparer.OrdinalIgnoreCase)
            .Select(route => $"Hub Core: AgentCore runs a chat on '{route}', which is not a Hub Core route. "
                + "Hub Core maps the chat in MapHubCore (with AddThreads); map AgentCore's other routes one by one, "
                + "not with MapAgentCoreHost, MapResponses or MapAgUi.")
            .Concat(chatRoutes
                .Concat(callRoutes)
                .GroupBy(route => route, StringComparer.OrdinalIgnoreCase)
                .Where(group => group.Count() > 1 && allowed.Contains(group.Key))
                .Select(group => $"Hub Core: '{group.Key}' is mapped twice. MapHubCore maps it (with AddThreads, AddPublicChat or AddPhone); map it nowhere else."))
            .ToList();

        if (problems.Count > 0)
        {
            throw new InvalidOperationException(string.Join(Environment.NewLine, problems));
        }
    }

    private static EntryTransport? TransportOf(RouteEndpoint endpoint)
    {
        foreach (var metadata in endpoint.Metadata)
        {
            var type = metadata.GetType();

            if (string.Equals(type.FullName, RouteTag, StringComparison.Ordinal)
                && type.GetProperty(TransportProperty)?.GetValue(metadata) is EntryTransport transport)
            {
                return transport;
            }
        }

        return null;
    }
}
