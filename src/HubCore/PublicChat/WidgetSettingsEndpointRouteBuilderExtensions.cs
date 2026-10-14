using HubCore.Chatwoot;
using HubCore.Desk;

using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.Extensions.Options;

namespace HubCore.PublicChat;

/// <summary>Maps the route the widget reads its settings from when it starts.</summary>
internal static class WidgetSettingsEndpointRouteBuilderExtensions
{
    /// <summary>Where the settings are read, under <see cref="PublicChatOptions.PublicPrefix"/>.</summary>
    public const string Path = "/widget/settings";

    /// <summary>
    /// Maps <c>GET {PublicPrefix}/widget/settings</c>, or nothing when the public route is disabled. Under the
    /// public prefix, it needs no sign-in and runs under the public rate limit.
    /// </summary>
    /// <param name="endpoints">The route builder to map on.</param>
    /// <param name="configuration">The configuration the Desk's address is read from.</param>
    /// <returns>The same route builder.</returns>
    public static IEndpointRouteBuilder MapWidgetSettings(this IEndpointRouteBuilder endpoints, IConfiguration configuration)
    {
        var settings = endpoints.ServiceProvider.GetRequiredService<IOptions<PublicChatOptions>>().Value;

        if (settings.Enabled)
        {
            var baseUrl = configuration[ChatwootOptions.SectionName + ":" + nameof(ChatwootOptions.BaseUrl)] ?? string.Empty;

            endpoints.MapGet(settings.PublicPrefix + Path, (IOptions<DeskOptions> desk) => Read(baseUrl, desk.Value))
                .WithName("getWidgetSettings")
                .WithTags("Widget");
        }

        return endpoints;
    }

    /// <summary>The settings, or <c>503</c> when this host has no Desk to send the widget to.</summary>
    private static Results<Ok<WidgetSettings>, ProblemHttpResult> Read(string baseUrl, DeskOptions desk)
        => baseUrl.Length > 0 && desk.InboxIdentifier.Length > 0
            ? TypedResults.Ok(new WidgetSettings(baseUrl, desk.InboxIdentifier))
            : TypedResults.Problem(statusCode: StatusCodes.Status503ServiceUnavailable, title: "The Desk is not set up.");
}
