using AgentCore.AspNetCore.DependencyInjection;

using HubCore.Builder;
using HubCore;
using HubCore.Threads;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the thread list.</summary>
public static class ThreadsExtensions
{
    /// <summary>
    /// Adds the thread list (<c>/v1/threads</c>, mapped by <c>MapHubCore</c>) and the AgentCore hook that lets a signed-in
    /// Person reach only the threads they own. The Responses route is guarded by
    /// <c>UseThreadSessions</c>, which the Implementation puts in its pipeline after the token check. Needs a Caller
    /// reader; a Visitor and an anonymous request are refused with 401.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddThreads(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature("Threads"))
        {
            return builder;
        }

        builder.RequirePort<ICallerReader>("Threads");
        builder.Services.AddOptions<AgentCoreOptions>().Configure(options => options.UseHooks<ThreadOwnerHook>());

        return builder.MapRoutes(endpoints => endpoints.MapThreads());
    }
}
