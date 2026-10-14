using HubCore.Builder;

namespace HubCore.Handoffs.Model;

internal static class VisitorPhoneExtensions
{
    /// <summary>Registers <see cref="VisitorPhone"/> and its options. Every feature that reads a typed number may call it.</summary>
    public static IHubCoreBuilder AddVisitorPhone(this IHubCoreBuilder builder)
    {
        if (builder.TryAddFeature("VisitorPhone"))
        {
            builder.Services.AddOptions<VisitorPhoneOptions>().Bind(builder.Configuration.GetSection(VisitorPhoneOptions.SectionName));
            builder.Services.AddSingleton<VisitorPhone>();
        }

        return builder;
    }
}
