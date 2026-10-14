using HubCore.ErpNext;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>
/// Registers the ERPNext client.
/// </summary>
public static class ErpNextServiceCollectionExtensions
{
    /// <summary>
    /// Adds <see cref="ErpNextClient"/> as a typed HTTP client, with <see cref="ErpNextOptions"/> checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configuration">Where <see cref="ErpNextOptions.SectionName"/> is read from.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddErpNextClient(this IServiceCollection services, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configuration);

        Options(services).Bind(configuration.GetSection(ErpNextOptions.SectionName));

        return services.AddHttpClient<ErpNextClient>();
    }

    /// <summary>
    /// Adds <see cref="ErpNextClient"/> as a typed HTTP client, with <see cref="ErpNextOptions"/> checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configure">Sets the options in code.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddErpNextClient(this IServiceCollection services, Action<ErpNextOptions> configure)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configure);

        Options(services).Configure(configure);

        return services.AddHttpClient<ErpNextClient>();
    }

    private static OptionsBuilder<ErpNextOptions> Options(IServiceCollection services)
        => services.AddOptions<ErpNextOptions>().ValidateDataAnnotations().ValidateOnStart();
}
