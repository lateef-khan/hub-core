using System.Globalization;

using HubCore.Chatwoot;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>
/// Registers the Chatwoot client: one unkeyed client, or one keyed client per identity (such as an
/// agent bot, a service user, and an administrator), each with its own options and token.
/// </summary>
public static class ChatwootServiceCollectionExtensions
{
    /// <summary>
    /// Adds <see cref="ChatwootClient"/> as a typed HTTP client, with <see cref="ChatwootOptions"/>
    /// bound from the <see cref="ChatwootOptions.SectionName"/> section and checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configuration">The configuration that holds the <see cref="ChatwootOptions.SectionName"/> section.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddChatwootClient(this IServiceCollection services, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configuration);

        Options(services, Microsoft.Extensions.Options.Options.DefaultName).Bind(configuration.GetSection(ChatwootOptions.SectionName));

        return services.AddHttpClient<ChatwootClient>();
    }

    /// <summary>
    /// Adds <see cref="ChatwootClient"/> as a typed HTTP client, with <see cref="ChatwootOptions"/>
    /// set in code and checked at startup.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configure">Sets the options.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddChatwootClient(this IServiceCollection services, Action<ChatwootOptions> configure)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configure);

        Options(services, Microsoft.Extensions.Options.Options.DefaultName).Configure(configure);

        return services.AddHttpClient<ChatwootClient>();
    }

    /// <summary>
    /// Adds a keyed <see cref="ChatwootClient"/>, resolved with <c>[FromKeyedServices(serviceKey)]</c>
    /// or <c>GetRequiredKeyedService</c>. Its <see cref="ChatwootOptions"/> are named options bound
    /// from <paramref name="configuration"/> itself and checked at startup; its
    /// <see cref="HttpClient"/> is a named client of the same name.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="serviceKey">The key, such as <c>"bot"</c>; its text is the options and HTTP client name.</param>
    /// <param name="configuration">The section to bind, such as <c>Chatwoot:Bot</c>.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddChatwootClient(this IServiceCollection services, object serviceKey, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(serviceKey);
        ArgumentNullException.ThrowIfNull(configuration);

        var name = NameOf(serviceKey);
        Options(services, name).Bind(configuration);

        return AddKeyedClient(services, serviceKey, name);
    }

    /// <summary>
    /// Adds a keyed <see cref="ChatwootClient"/>, resolved with <c>[FromKeyedServices(serviceKey)]</c>
    /// or <c>GetRequiredKeyedService</c>. Its <see cref="ChatwootOptions"/> are named options set in
    /// code and checked at startup; its <see cref="HttpClient"/> is a named client of the same name.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="serviceKey">The key, such as <c>"bot"</c>; its text is the options and HTTP client name.</param>
    /// <param name="configure">Sets the options.</param>
    /// <returns>The client's HTTP client builder, to add handlers such as resilience.</returns>
    public static IHttpClientBuilder AddChatwootClient(this IServiceCollection services, object serviceKey, Action<ChatwootOptions> configure)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(serviceKey);
        ArgumentNullException.ThrowIfNull(configure);

        var name = NameOf(serviceKey);
        Options(services, name).Configure(configure);

        return AddKeyedClient(services, serviceKey, name);
    }

    private static OptionsBuilder<ChatwootOptions> Options(IServiceCollection services, string name)
        => services.AddOptions<ChatwootOptions>(name).ValidateDataAnnotations().ValidateOnStart();

    private static string NameOf(object serviceKey)
        => "HubCore.Chatwoot:" + Convert.ToString(serviceKey, CultureInfo.InvariantCulture);

    private static IHttpClientBuilder AddKeyedClient(IServiceCollection services, object serviceKey, string name)
    {
        services.AddKeyedTransient(serviceKey, (provider, _) => new ChatwootClient(
            provider.GetRequiredService<IHttpClientFactory>().CreateClient(name),
            Microsoft.Extensions.Options.Options.Create(provider.GetRequiredService<IOptionsMonitor<ChatwootOptions>>().Get(name))));

        return services.AddHttpClient(name);
    }
}
