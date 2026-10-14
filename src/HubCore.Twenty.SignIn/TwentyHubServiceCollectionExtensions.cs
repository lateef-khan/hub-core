using HubCore.Twenty.SignIn;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>
/// Registers the CRM sign-in client.
/// </summary>
public static class TwentyHubServiceCollectionExtensions
{
    /// <summary>
    /// Adds <see cref="TwentyHubClient"/> as a typed HTTP client, with <see cref="TwentyHubOptions"/>
    /// checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configuration">Where <see cref="TwentyHubOptions.SectionName"/> is read from.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddTwentyHubClient(this IServiceCollection services, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configuration);

        Options(services).Bind(configuration.GetSection(TwentyHubOptions.SectionName));

        return services.AddHttpClient<TwentyHubClient>();
    }

    /// <summary>
    /// Adds <see cref="TwentyHubClient"/> as a typed HTTP client, with <see cref="TwentyHubOptions"/>
    /// checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configure">Sets the options in code.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddTwentyHubClient(this IServiceCollection services, Action<TwentyHubOptions> configure)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configure);

        Options(services).Configure(configure);

        return services.AddHttpClient<TwentyHubClient>();
    }

    private static OptionsBuilder<TwentyHubOptions> Options(IServiceCollection services)
        => services.AddOptions<TwentyHubOptions>().ValidateDataAnnotations().ValidateOnStart();
}
