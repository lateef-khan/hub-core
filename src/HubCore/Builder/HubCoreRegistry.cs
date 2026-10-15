using Microsoft.AspNetCore.Routing;
using Microsoft.Extensions.DependencyInjection;

namespace HubCore.Builder;

/// <summary>
/// What the features added on one <see cref="IHubCoreBuilder"/> declared: the ports each needs and the
/// routes each maps. One instance per service collection, kept in it as a singleton.
/// </summary>
internal sealed class HubCoreRegistry
{
    private readonly HashSet<string> _features = new(StringComparer.Ordinal);
    private readonly List<RequiredPort> _ports = [];
    private readonly List<Action<IEndpointRouteBuilder>> _routes = [];

    public IReadOnlyList<RequiredPort> Ports => _ports;

    public IReadOnlyList<Action<IEndpointRouteBuilder>> Routes => _routes;

    /// <summary>The registry of a service collection, added on first use.</summary>
    public static HubCoreRegistry Of(IServiceCollection services)
    {
        ArgumentNullException.ThrowIfNull(services);

        if (services.FirstOrDefault(d => d.ServiceType == typeof(HubCoreRegistry))?.ImplementationInstance is HubCoreRegistry registry)
        {
            return registry;
        }

        registry = new HubCoreRegistry();
        services.AddSingleton(registry);
        return registry;
    }

    public bool AddFeature(string feature)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(feature);

        return _features.Add(feature);
    }

    public bool HasFeature(string feature)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(feature);

        return _features.Contains(feature);
    }

    public void RequirePort(string feature, Type port, string? whenFeature = null)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(feature);
        ArgumentNullException.ThrowIfNull(port);

        var required = new RequiredPort(feature, port, whenFeature);

        if (!_ports.Contains(required))
        {
            _ports.Add(required);
        }
    }

    public void MapRoutes(Action<IEndpointRouteBuilder> map)
    {
        ArgumentNullException.ThrowIfNull(map);

        _routes.Add(map);
    }
}
