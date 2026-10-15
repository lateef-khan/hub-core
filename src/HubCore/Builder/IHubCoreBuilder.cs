using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

namespace HubCore.Builder;

/// <summary>
/// What <c>AddHubCore</c> returns. Hub Core's features and the Implementation's ports are added on it.
/// </summary>
public interface IHubCoreBuilder
{
    /// <summary>The host's services.</summary>
    IServiceCollection Services { get; }

    /// <summary>The host's configuration, which the features read their options from.</summary>
    IConfiguration Configuration { get; }
}
