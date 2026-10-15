using System.Globalization;

using HubCore.Launcher;

using Microsoft.Extensions.Hosting;

namespace HubCore.Desk;

/// <summary>
/// Brings the Desk users that were linked before up to what the Hub now does at link time. Each member of the account
/// that a Person holds through a ready Desk link joins the Chat inbox and the Phone inbox; administrators and staff no
/// Person holds are left out of that. Each member gets the handoff alerts turned on, once. It runs at every start; a
/// member Chatwoot refuses to change is logged and the rest go on. It never stops the start.
/// </summary>
internal sealed partial class DeskAlertsBackfill(IServiceScopeFactory scopes, ILogger<DeskAlertsBackfill> logger) : BackgroundService
{
    /// <inheritdoc />
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        try
        {
            await using var scope = scopes.CreateAsyncScope();
            var users = scope.ServiceProvider.GetRequiredService<DeskUsers>();
            var alerts = scope.ServiceProvider.GetRequiredService<DeskAlerts>();
            var links = scope.ServiceProvider.GetRequiredService<ILinkedUserStore>();

            foreach (var userId in await users.MembersAsync(stoppingToken).ConfigureAwait(false))
            {
                var link = await links.FindByExternalIdAsync(HubApps.Desk, userId.ToString(CultureInfo.InvariantCulture), stoppingToken)
                    .ConfigureAwait(false);

                if (link is { Ready: true })
                {
                    try
                    {
                        await users.JoinInboxAsync(userId, stoppingToken).ConfigureAwait(false);
                    }
                    catch (HttpRequestException refused)
                    {
                        LogJoinSkipped(refused, userId);
                    }
                }

                await alerts.TryTurnOnAsync(userId, stoppingToken).ConfigureAwait(false);
            }
        }
        catch (Exception e) when (e is not OperationCanceledException)
        {
            LogBackfillFailed(e);
        }
    }

    [LoggerMessage(Level = LogLevel.Warning, Message = "Could not add Desk user {UserId} to the Chat inbox and the Phone inbox.")]
    private partial void LogJoinSkipped(Exception failure, int userId);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Could not bring the Desk users that were linked before up to date.")]
    private partial void LogBackfillFailed(Exception failure);
}
