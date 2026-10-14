using HubCore.Builder;

using Microsoft.AspNetCore.Routing;
using Microsoft.Extensions.DependencyInjection;

namespace Microsoft.AspNetCore.Builder;

/// <summary>Maps the routes of every Hub Core feature the host added.</summary>
public static class HubCoreEndpointRouteBuilderExtensions
{
    /// <summary>Maps the routes of every feature added on the Hub Core builder, in the order the features were added.</summary>
    /// <param name="endpoints">The host's endpoints.</param>
    /// <returns>The endpoints.</returns>
    /// <exception cref="InvalidOperationException">When <c>AddHubCore</c> was not called.</exception>
    public static IEndpointRouteBuilder MapHubCore(this IEndpointRouteBuilder endpoints)
    {
        ArgumentNullException.ThrowIfNull(endpoints);

        var registry = endpoints.ServiceProvider.GetService<HubCoreRegistry>()
            ?? throw new InvalidOperationException("Hub Core is not added. Call services.AddHubCore(configuration) first.");

        foreach (var map in registry.Routes)
        {
            map(endpoints);
        }

        return endpoints;
    }
}
