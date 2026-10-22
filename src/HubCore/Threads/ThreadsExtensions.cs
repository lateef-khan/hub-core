using AgentCore.AspNetCore.DependencyInjection;

using HubCore.Agents;
using HubCore.Builder;
using HubCore;
using HubCore.Feedback;
using HubCore.Threads;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the thread list.</summary>
public static class ThreadsExtensions
{
    /// <summary>
    /// Adds the signed-in chat and its thread list, which <c>MapHubCore</c> maps: AgentCore's AG-UI and Responses routes
    /// on <see cref="HubRoutes.ChatAgUiPattern"/> and <see cref="HubRoutes.ChatResponsesPattern"/>, and the thread list on
    /// <see cref="HubRoutes.ThreadsPattern"/>. A signed-in Person reaches only the threads they own, on every one of
    /// them, and the entry Agent picker picks the Agent of each turn. When the Implementation registers an
    /// <see cref="IAnswerFeedbackStore"/>, <c>MapHubCore</c> also maps the thumbs routes (<see cref="HubRoutes.FeedbackPattern"/>). Needs a Caller reader and an entry Agent picker; a
    /// Visitor and an anonymous request are refused with 401 on the thread list.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddThreads(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature(AgentCoreRouteCheck.ThreadsFeature))
        {
            return builder;
        }

        builder.RequirePort<ICallerReader>(AgentCoreRouteCheck.ThreadsFeature);
        builder.RequirePort<IEntryAgentPicker>(AgentCoreRouteCheck.ThreadsFeature);
        builder.Services.AddOptions<AgentCoreOptions>().Configure(options => options.UseHooks<EntryAgentHook>().UseHooks<ThreadOwnerHook>());

        return builder.MapRoutes(endpoints => endpoints.MapThreads().MapAnswerFeedback().MapStaffChat());
    }
}
