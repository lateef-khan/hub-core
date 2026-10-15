using HubCore.Builder;

using Microsoft.Extensions.Options;

namespace HubCore.PublicChat;

/// <summary>The public chat's AG-UI route, when this host maps one.</summary>
internal static class PublicChatRoute
{
    /// <summary>The feature name <c>AddPublicChat</c> claims.</summary>
    public const string Feature = "PublicChat";

    /// <summary>Reads the route the widget's turns run on.</summary>
    /// <param name="services">The host's services.</param>
    /// <returns><see cref="PublicChatOptions.Pattern"/>, or <see langword="null"/> when the public chat is not added or is off.</returns>
    public static string? Of(IServiceProvider services)
    {
        ArgumentNullException.ThrowIfNull(services);

        return services.GetService<HubCoreRegistry>()?.HasFeature(Feature) == true
            && services.GetRequiredService<IOptions<PublicChatOptions>>().Value is { Enabled: true } options
            ? options.Pattern
            : null;
    }
}
