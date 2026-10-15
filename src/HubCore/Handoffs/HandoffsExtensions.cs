using HubCore;
using HubCore.Builder;
using HubCore.Calls;
using HubCore.Handoffs.Bot;
using HubCore.Handoffs.Model;

using Microsoft.Extensions.DependencyInjection.Extensions;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the handoff to staff.</summary>
public static class HandoffsExtensions
{
    internal const string Feature = "Handoffs";

    /// <summary>
    /// Adds the tools that hand a chat to staff in the Desk: <c>request_human</c>, <c>business_hours</c>,
    /// <c>known_contact</c>, <c>check_contact</c>, <c>list_teams</c>, and <c>list_contact_fields</c>. They are bound to
    /// the Agent by <c>UseHubTools</c>. It adds the Desk and the cache (<c>AddCache</c>), and reads <see cref="CallbackOptions"/> from the
    /// <c>Callback</c> section. <c>request_human</c> opens the chat for the team and leaves a private summary; nobody calls back. When <see cref="PhoneExtensions.AddPhone"/> is also added, it adds the handlers that
    /// post the ring note and give the conversation to the member of staff who answers, for the Implementation's phone client
    /// to call from a scope per call event; the host then needs a Person directory and a Linked user store.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddHandoffs(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature(Feature))
        {
            return builder;
        }

        // The ring note and the assignment on answer are told apart from their repeats through the cache, so it must be a real one.
        builder.AddCache().AddDesk().AddVisitorPhone().AddCallbackOptions().AddBusinessHours();
        builder.RequirePort<IPersonDirectory>(Feature, PhoneExtensions.Feature);
        builder.RequirePort<ILinkedUserStore>(Feature, PhoneExtensions.Feature);

        builder.Services.TryAddSingleton<PhoneLookups>();
        builder.Services.TryAddSingleton<CheckContactTool>();
        builder.Services.AddScoped<RequestHumanTool>();
        builder.Services.AddScoped<KnownContactTool>();
        builder.Services.AddScoped<ListTeamsTool>();
        builder.Services.AddScoped<ListContactFieldsTool>();

        return builder.AddCallbackHandlers();
    }
}
