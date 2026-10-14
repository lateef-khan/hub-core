using HubCore.Chatwoot;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>
/// Registers the Chatwoot client.
/// </summary>
public static class ChatwootServiceCollectionExtensions
{
    /// <summary>
    /// Adds <see cref="ChatwootClient"/> as a typed HTTP client, with <see cref="ChatwootOptions"/>
    /// checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configuration">Where <see cref="ChatwootOptions.SectionName"/> is read from.</param>
    /// <returns>The same collection.</returns>
    public static IServiceCollection AddChatwootClient(this IServiceCollection services, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configuration);

        AddClient(services).Bind(configuration.GetSection(ChatwootOptions.SectionName));

        return services;
    }

    /// <summary>
    /// Adds <see cref="ChatwootClient"/> as a typed HTTP client, with <see cref="ChatwootOptions"/>
    /// checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configure">Sets the options in code.</param>
    /// <returns>The same collection.</returns>
    public static IServiceCollection AddChatwootClient(this IServiceCollection services, Action<ChatwootOptions> configure)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configure);

        AddClient(services).Configure(configure);

        return services;
    }

    private static OptionsBuilder<ChatwootOptions> AddClient(IServiceCollection services)
    {
        services.AddHttpClient<ChatwootClient>();

        return services.AddOptions<ChatwootOptions>().ValidateDataAnnotations().ValidateOnStart();
    }
}
