using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

namespace HubCore.Builder;

internal sealed class HubCoreBuilder(IServiceCollection services, IConfiguration configuration) : IHubCoreBuilder
{
    public IServiceCollection Services { get; } = services;

    public IConfiguration Configuration { get; } = configuration;
}
