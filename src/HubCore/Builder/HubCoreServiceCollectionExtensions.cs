using HubCore;
using HubCore.Builder;
using HubCore.Callers;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Hosting;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds Hub Core and registers the ports the Implementation fills.</summary>
public static class HubCoreServiceCollectionExtensions
{
    /// <summary>
    /// Adds Hub Core with <see cref="ClaimsCallerReader"/> as the Caller reader, and two startup checks that stop the
    /// host: one when an added feature needs a port nobody registered, one when an AgentCore chat route is mapped
    /// anywhere but on the routes <c>MapHubCore</c> maps.
    /// </summary>
    /// <param name="services">The host's services.</param>
    /// <param name="configuration">The host's configuration.</param>
    /// <returns>The builder the features and ports are added on.</returns>
    public static IHubCoreBuilder AddHubCore(this IServiceCollection services, IConfiguration configuration)
    {
        ArgumentNullException.ThrowIfNull(services);
        ArgumentNullException.ThrowIfNull(configuration);

        HubCoreRegistry.Of(services);
        services.TryAddSingleton<ICallerReader, ClaimsCallerReader>();
        services.TryAddEnumerable(ServiceDescriptor.Singleton<IHostedService, HubCorePortCheck>());
        services.TryAddEnumerable(ServiceDescriptor.Singleton<IStartupFilter, AgentCoreRouteCheck>());

        return new HubCoreBuilder(services, configuration);
    }

    /// <summary>Registers the Implementation's Caller reader in place of <see cref="ClaimsCallerReader"/>.</summary>
    /// <typeparam name="T">The Caller reader.</typeparam>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="lifetime">The reader's lifetime.</param>
    /// <returns>The builder.</returns>
    public static IHubCoreBuilder UseCallerReader<T>(this IHubCoreBuilder builder, ServiceLifetime lifetime = ServiceLifetime.Scoped)
        where T : class, ICallerReader
        => builder.Use<ICallerReader, T>(lifetime);

    /// <summary>Registers the Implementation's Person directory.</summary>
    /// <typeparam name="T">The Person directory.</typeparam>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="lifetime">The directory's lifetime.</param>
    /// <returns>The builder.</returns>
    public static IHubCoreBuilder UsePersonDirectory<T>(this IHubCoreBuilder builder, ServiceLifetime lifetime = ServiceLifetime.Scoped)
        where T : class, IPersonDirectory
        => builder.Use<IPersonDirectory, T>(lifetime);

    /// <summary>Registers the Implementation's entry Agent picker.</summary>
    /// <typeparam name="T">The entry Agent picker.</typeparam>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="lifetime">The picker's lifetime.</param>
    /// <returns>The builder.</returns>
    public static IHubCoreBuilder UseEntryAgentPicker<T>(this IHubCoreBuilder builder, ServiceLifetime lifetime = ServiceLifetime.Scoped)
        where T : class, IEntryAgentPicker
        => builder.Use<IEntryAgentPicker, T>(lifetime);

    /// <summary>Registers the Implementation's Linked user store.</summary>
    /// <typeparam name="T">The Linked user store.</typeparam>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="lifetime">The store's lifetime.</param>
    /// <returns>The builder.</returns>
    public static IHubCoreBuilder UseLinkedUserStore<T>(this IHubCoreBuilder builder, ServiceLifetime lifetime = ServiceLifetime.Scoped)
        where T : class, ILinkedUserStore
        => builder.Use<ILinkedUserStore, T>(lifetime);

    /// <summary>Registers the Implementation's Phone System.</summary>
    /// <typeparam name="T">The Phone System.</typeparam>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="lifetime">The Phone System's lifetime.</param>
    /// <returns>The builder.</returns>
    public static IHubCoreBuilder UsePhoneSystem<T>(this IHubCoreBuilder builder, ServiceLifetime lifetime = ServiceLifetime.Scoped)
        where T : class, IPhoneSystem
        => builder.Use<IPhoneSystem, T>(lifetime);

    /// <summary>
    /// Registers the Implementation's answer feedback store. It is optional: with none, the chat shows no thumbs under
    /// an answer and <c>MapHubCore</c> maps no feedback route.
    /// </summary>
    /// <typeparam name="T">The answer feedback store.</typeparam>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="lifetime">The store's lifetime.</param>
    /// <returns>The builder.</returns>
    public static IHubCoreBuilder UseAnswerFeedbackStore<T>(this IHubCoreBuilder builder, ServiceLifetime lifetime = ServiceLifetime.Scoped)
        where T : class, IAnswerFeedbackStore
        => builder.Use<IAnswerFeedbackStore, T>(lifetime);

    private static IHubCoreBuilder Use<TPort, T>(this IHubCoreBuilder builder, ServiceLifetime lifetime)
        where TPort : class
        where T : class, TPort
    {
        ArgumentNullException.ThrowIfNull(builder);

        builder.Services.RemoveAll<TPort>();
        builder.Services.Add(ServiceDescriptor.Describe(typeof(TPort), typeof(T), lifetime));
        return builder;
    }
}
