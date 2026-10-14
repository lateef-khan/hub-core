using HubCore.Frappe;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>
/// Registers the Frappe client.
/// </summary>
public static class FrappeServiceCollectionExtensions
{
    /// <summary>
    /// Adds <see cref="FrappeClient"/> as a typed HTTP client, with <see cref="FrappeOptions"/> checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configuration">Where <see cref="FrappeOptions.SectionName"/> is read from.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddFrappeClient(this IServiceCollection services, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configuration);

        Options(services).Bind(configuration.GetSection(FrappeOptions.SectionName));

        return services.AddHttpClient<FrappeClient>();
    }

    /// <summary>
    /// Adds <see cref="FrappeClient"/> as a typed HTTP client, with <see cref="FrappeOptions"/> checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configure">Sets the options in code.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddFrappeClient(this IServiceCollection services, Action<FrappeOptions> configure)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configure);

        Options(services).Configure(configure);

        return services.AddHttpClient<FrappeClient>();
    }

    private static OptionsBuilder<FrappeOptions> Options(IServiceCollection services)
        => services.AddOptions<FrappeOptions>().ValidateDataAnnotations().ValidateOnStart();
}
