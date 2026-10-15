using HubCore.Builder;

using Microsoft.Extensions.DependencyInjection.Extensions;

namespace HubCore.Handoffs.Bot;

internal static class CallbackOptionsExtensions
{
    /// <summary>Binds <see cref="CallbackOptions"/>. The handoff tools and the phone calls both read them, so either may add them first.</summary>
    public static IHubCoreBuilder AddCallbackOptions(this IHubCoreBuilder builder)
    {
        if (builder.TryAddFeature("CallbackOptions"))
        {
            builder.Services.AddOptions<CallbackOptions>().Bind(builder.Configuration.GetSection(CallbackOptions.SectionName));
        }

        return builder;
    }

    /// <summary>Registers <see cref="BusinessHoursTool"/>. The handoff tools and the transfer of a phone call both ask whether the office is open.</summary>
    public static IHubCoreBuilder AddBusinessHours(this IHubCoreBuilder builder)
    {
        if (builder.TryAddFeature("BusinessHours"))
        {
            builder.Services.TryAddSingleton(TimeProvider.System);
            builder.Services.AddScoped<BusinessHoursTool>();
        }

        return builder;
    }
}
