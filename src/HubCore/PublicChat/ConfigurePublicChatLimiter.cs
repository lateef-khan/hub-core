using System.Threading.RateLimiting;

using Microsoft.AspNetCore.RateLimiting;
using Microsoft.Extensions.Options;

namespace HubCore.PublicChat;

/// <summary>Builds the two limits every public route runs under.</summary>
internal sealed class ConfigurePublicChatLimiter(IOptions<PublicChatOptions> options)
    : IConfigureOptions<RateLimiterOptions>
{
    private const string Unpartitioned = "public-chat";

    public void Configure(RateLimiterOptions limiter)
    {
        ArgumentNullException.ThrowIfNull(limiter);

        var settings = options.Value;

        limiter.GlobalLimiter = PartitionedRateLimiter.CreateChained(
            PartitionedRateLimiter.Create<HttpContext, string>(context => PerCaller(context, settings)),
            PartitionedRateLimiter.Create<HttpContext, string>(context => InTotal(context, settings)));
    }

    private static RateLimitPartition<string> PerCaller(HttpContext context, PublicChatOptions settings)
    {
        if (!IsPublicChat(context, settings))
        {
            return RateLimitPartition.GetNoLimiter(Unpartitioned);
        }

        return RateLimitPartition.GetFixedWindowLimiter(CallerKey(context), _ => new FixedWindowRateLimiterOptions
        {
            PermitLimit = settings.PermitsPerWindow,
            Window = TimeSpan.FromSeconds(settings.WindowSeconds),
            // Zero: a caller over the limit is told so now. Holding the request open until a permit
            // frees would spend a connection to deliver the same answer later.
            QueueLimit = 0,
        });
    }

    private static RateLimitPartition<string> InTotal(HttpContext context, PublicChatOptions settings)
    {
        if (!IsPublicChat(context, settings))
        {
            return RateLimitPartition.GetNoLimiter(Unpartitioned);
        }

        return RateLimitPartition.GetConcurrencyLimiter(Unpartitioned, _ => new ConcurrencyLimiterOptions
        {
            PermitLimit = settings.MaxConcurrentTurns,
            QueueLimit = 0,
        });
    }

    private static bool IsPublicChat(HttpContext context, PublicChatOptions settings)
        => settings.Enabled
            && context.Request.Path.StartsWithSegments(settings.PublicPrefix, StringComparison.OrdinalIgnoreCase);

    /// <summary>Who the limit counts against.</summary>
    private static string CallerKey(HttpContext context)
        => context.Connection.RemoteIpAddress?.ToString() ?? "unknown";
}
