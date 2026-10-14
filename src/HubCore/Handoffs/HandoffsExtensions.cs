using HubCore.Builder;
using HubCore.Calls;
using HubCore.Handoffs.Bot;
using HubCore.Handoffs.Model;

using Microsoft.Extensions.DependencyInjection.Extensions;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the handoff to staff.</summary>
public static class HandoffsExtensions
{
    /// <summary>
    /// Adds the tools that hand a chat to staff in the Desk: <c>request_human</c>, <c>business_hours</c>,
    /// <c>known_contact</c>, <c>check_contact</c>, <c>list_teams</c>, and <c>list_contact_fields</c>. They are bound to
    /// the Agent by <c>UseHubTools</c>. It adds the Desk, and reads <see cref="CallbackOptions"/> from the
    /// <c>Callback</c> section.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddHandoffs(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature("Handoffs"))
        {
            return builder;
        }

        builder.AddDesk().AddVisitorPhone().AddCallbackOptions().AddBusinessHours();

        builder.Services.TryAddSingleton<PhoneLookups>();
        builder.Services.TryAddSingleton<CheckContactTool>();
        builder.Services.AddScoped<RequestHumanTool>();
        builder.Services.AddScoped<KnownContactTool>();
        builder.Services.AddScoped<ListTeamsTool>();
        builder.Services.AddScoped<ListContactFieldsTool>();

        return builder;
    }
}
