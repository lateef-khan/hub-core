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
    /// <returns>The same collection.</returns>
    public static IServiceCollection AddTwentyHubClient(this IServiceCollection services, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configuration);

        AddClient(services).Bind(configuration.GetSection(TwentyHubOptions.SectionName));

        return services;
    }

    /// <summary>
    /// Adds <see cref="TwentyHubClient"/> as a typed HTTP client, with <see cref="TwentyHubOptions"/>
    /// checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configure">Sets the options in code.</param>
    /// <returns>The same collection.</returns>
    public static IServiceCollection AddTwentyHubClient(this IServiceCollection services, Action<TwentyHubOptions> configure)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configure);

        AddClient(services).Configure(configure);

        return services;
    }

    private static OptionsBuilder<TwentyHubOptions> AddClient(IServiceCollection services)
    {
        services.AddHttpClient<TwentyHubClient>();

        return services.AddOptions<TwentyHubOptions>().ValidateDataAnnotations().ValidateOnStart();
    }
}
