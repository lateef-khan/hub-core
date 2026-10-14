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
    internal const string Feature = "Phone";

    /// <summary>
    /// Adds what puts the Agent's phone calls on Desk threads: the thread lookup, the lines and notes of a call, the
    /// transfer to staff, and the call back when the transfer fails. It adds the Desk, reads
    /// <see cref="PhoneTransferOptions"/> from the <c>PhoneTransfer</c> section, and needs a Phone System and
    /// <c>Desk:InboxId</c>. The Implementation binds the tools with <c>UseHubTools</c>; the hook that puts each
    /// call on its thread comes with this call. When <see cref="HandoffsExtensions.AddHandoffs"/> is also added, it adds the ring note and
    /// call-back handlers too.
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
            .Validate(options => options.InboxId > 0, $"{DeskOptions.SectionName}:{nameof(DeskOptions.InboxId)} must be set for phone calls.")
            .ValidateOnStart();

        builder.Services.AddScoped<PhoneThreads>();
        builder.Services.TryAddSingleton<PhoneLookups>();
        builder.Services.AddScoped<CallLines>();
        builder.Services.AddSingleton<CallNotes>();
        builder.Services.AddScoped<PhoneCallback>();
        builder.Services.AddScoped<TransferToStaffTool>();
        builder.Services.AddSingleton<IChannelCommandHandler<TransferCommand, CallTransferOutcome>, PhoneCallTransfer>();
        builder.Services.AddOptions<PhoneTransferOptions>().Bind(builder.Configuration.GetSection(PhoneTransferOptions.SectionName));
        builder.Services.AddHostedService<PhoneDepartmentCheck>();
        builder.Services.AddOptions<AgentCoreOptions>().Configure(options => options.UseHooks<ChatwootPhoneHook>());

        return builder.AddCallbackHandlers();
    }
}
