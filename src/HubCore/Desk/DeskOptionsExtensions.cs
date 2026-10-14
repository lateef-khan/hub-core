using HubCore.Builder;

namespace HubCore.Desk;

internal static class DeskOptionsExtensions
{
    /// <summary>Binds <see cref="DeskOptions"/>. Both the widget settings and the Desk need them, so either may add them first.</summary>
    public static IHubCoreBuilder AddDeskOptions(this IHubCoreBuilder builder)
    {
        if (builder.TryAddFeature("DeskOptions"))
        {
            builder.Services.AddOptions<DeskOptions>().Bind(builder.Configuration.GetSection(DeskOptions.SectionName));
        }

        return builder;
    }
}
