using HubCore.Twenty.SignIn;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>
/// Registers the CRM sign-in client.
/// </summary>
public static class TwentySignInServiceCollectionExtensions
{
    /// <summary>
    /// Adds <see cref="CrmUsers"/>, with <see cref="TwentySignInOptions"/> checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configuration">Where <see cref="TwentySignInOptions.SectionName"/> is read from.</param>
    /// <returns>The same collection.</returns>
    public static IServiceCollection AddTwentySignIn(this IServiceCollection services, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configuration);

        AddClient(services).Bind(configuration.GetSection(TwentySignInOptions.SectionName));

        return services;
    }

    /// <summary>
    /// Adds <see cref="CrmUsers"/>, with <see cref="TwentySignInOptions"/> checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configure">Sets the options in code.</param>
    /// <returns>The same collection.</returns>
    public static IServiceCollection AddTwentySignIn(this IServiceCollection services, Action<TwentySignInOptions> configure)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configure);

        AddClient(services).Configure(configure);

        return services;
    }

    private static OptionsBuilder<TwentySignInOptions> AddClient(IServiceCollection services)
    {
        services.TryAddSingleton(TimeProvider.System);
        services.AddHttpClient<CrmUsers>();

        return services.AddOptions<TwentySignInOptions>().ValidateDataAnnotations().ValidateOnStart();
    }
}
