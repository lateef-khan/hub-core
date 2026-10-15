using System.Globalization;
using System.Threading.RateLimiting;

using HubCore.Builder;
using HubCore.Desk;
using HubCore.Handoffs.Model;
using HubCore.PublicChat;

using Microsoft.AspNetCore.RateLimiting;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the public widget backend.</summary>
public static class PublicChatExtensions
{
    /// <summary>
    /// Adds the public chat options, the rate limiter they configure, and the widget's routes (the AG-UI chat and the
    /// widget settings), which <c>MapHubCore</c> maps. Adds the Desk too (<see cref="DeskExtensions.AddDesk"/>), so every
    /// public turn goes through the Desk turn, on whatever route <see cref="PublicChatOptions.Pattern"/> and
    /// <see cref="PublicChatOptions.Entry"/> make, and the host needs the Desk's settings (<c>Chatwoot:*</c> and
    /// <c>Desk:InboxIdentifier</c>). The Implementation puts <c>UseRateLimiter</c> in its pipeline.
    /// </summary>
    /// <remarks>
    /// The limiter is set as <c>RateLimiterOptions.GlobalLimiter</c>, so an Implementation that sets its own global
    /// limiter replaces this one, or is replaced by it, whichever is configured last.
    /// </remarks>
    /// <param name="builder">The Hub Core builder.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddPublicChat(this IHubCoreBuilder builder)
    {
        ArgumentNullException.ThrowIfNull(builder);

        if (!builder.TryAddFeature(PublicChatRoute.Feature))
        {
            return builder;
        }

        builder.AddDesk().AddPublicChatOptions().AddVisitorPhone();

        builder.Services.AddRateLimiter(limiter =>
        {
            limiter.RejectionStatusCode = StatusCodes.Status429TooManyRequests;

            // Retry-After turns a refusal into something a caller can act on rather than retry
            // against. The widget shows it; a script that ignores it is refused again.
            limiter.OnRejected = static (context, cancellationToken) =>
            {
                if (context.Lease.TryGetMetadata(MetadataName.RetryAfter, out var after))
                {
                    context.HttpContext.Response.Headers.RetryAfter =
                        ((int)after.TotalSeconds).ToString(NumberFormatInfo.InvariantInfo);
                }

                return ValueTask.CompletedTask;
            };
        });

        // Configured after AddRateLimiter, because the options it needs are only resolvable once
        // the container is built.
        builder.Services.AddSingleton<IConfigureOptions<RateLimiterOptions>, ConfigurePublicChatLimiter>();

        return builder.MapRoutes(endpoints =>
        {
            endpoints.MapPublicChat();
            endpoints.MapWidgetSettings(builder.Configuration);
        });
    }

    /// <summary>Binds <see cref="PublicChatOptions"/>. The Desk turn reads the Visitor header from them too.</summary>
    internal static IHubCoreBuilder AddPublicChatOptions(this IHubCoreBuilder builder)
    {
        if (builder.TryAddFeature("PublicChatOptions"))
        {
            builder.Services.AddOptions<PublicChatOptions>().Bind(builder.Configuration.GetSection(PublicChatOptions.SectionName));
        }

        return builder;
    }
}
