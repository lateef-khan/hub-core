using AgentCore.Application.Conversation.Commands;
using AgentCore.AspNetCore.DependencyInjection;

using HubCore;
using HubCore.Builder;
using HubCore.Calls;
using HubCore.Desk;
using HubCore.Handoffs.Bot;
using HubCore.Handoffs.Model;

using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds AI phone calls.</summary>
public static class PhoneExtensions
{
    internal const string Feature = AgentCoreRouteCheck.PhoneFeature;

    /// <summary>
    /// Adds what puts the Agent's phone calls on Desk threads: the thread lookup, the lines and notes of a call, the
    /// transfer to staff, which leaves the AI's summary in the call's conversation and opens it for staff first. It adds
    /// the Desk, reads <see cref="PhoneTransferOptions"/> from the <c>PhoneTransfer</c> section, and needs a Phone System
    /// and <c>Desk:PhoneInboxId</c>, the Phone inbox the calls are put in. The Implementation binds the tools with <c>UseHubTools</c>; the hook that puts each
    /// call on its thread comes with this call. With <c>PhoneTransfer:Via</c> set to <c>Refer</c> it leaves the transfer to AgentCore's SIP REFER and registers no handler. When <see cref="HandoffsExtensions.AddHandoffs"/> is also added, it adds the ring note and
    /// the handler that gives the conversation to the member of staff who answers.
    /// <para>
    /// <c>MapHubCore</c> maps AgentCore's call route on <see cref="HubRoutes.PhoneCallPattern"/>, and WebSockets are on for
    /// the app, so the host calls neither <c>MapCall</c> nor <c>UseWebSockets</c>. A host that maps the call route again on
    /// the same address stops at startup. Needs <c>AddAgentCore</c> in the host.
    /// </para>
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddPhone(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature(Feature))
        {
            return builder;
        }

        builder.RequirePort<IPhoneSystem>(Feature);
        builder.AddDesk().AddVisitorPhone().AddCallbackOptions().AddBusinessHours();

        builder.Services.AddOptions<DeskOptions>()
            .Validate(options => options.PhoneInboxId > 0, $"{DeskOptions.SectionName}:{nameof(DeskOptions.PhoneInboxId)} must be set for phone calls.")
            .ValidateOnStart();

        builder.Services.AddScoped<PhoneThreads>();
        builder.Services.TryAddSingleton<PhoneLookups>();
        builder.Services.AddScoped<CallLines>();
        builder.Services.AddSingleton<CallNotes>();
        builder.Services.AddScoped<TransferToStaffTool>();
        builder.Services.AddOptions<PhoneTransferOptions>().Bind(builder.Configuration.GetSection(PhoneTransferOptions.SectionName));

        // With Via=Refer no handler is registered, and AgentCore sends the SIP REFER from the AI session itself.
        if (builder.Configuration.GetSection(PhoneTransferOptions.SectionName).Get<PhoneTransferOptions>()?.Via is not PhoneTransferVia.Refer)
        {
            builder.Services.AddSingleton<IChannelCommandHandler<TransferCommand, CallTransferOutcome>, PhoneCallTransfer>();
        }

        builder.Services.AddHostedService<PhoneDepartmentCheck>();
        builder.Services.AddOptions<AgentCoreOptions>().Configure(options => options.UseHooks<ChatwootPhoneHook>());
        builder.Services.TryAddEnumerable(ServiceDescriptor.Singleton<IStartupFilter, PhoneWebSocketsFilter>());

        return builder.MapRoutes(endpoints => endpoints.MapPhoneCall()).AddCallbackHandlers();
    }
}
