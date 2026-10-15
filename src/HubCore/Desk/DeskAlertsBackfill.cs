using Microsoft.Extensions.Hosting;

namespace HubCore.Desk;

/// <summary>
/// Turns the handoff alerts on, once, for the Desk users that were linked before the Hub did it at link time. It runs
/// at every start and changes only a user the Hub has not done it for. It never stops the start.
/// </summary>
internal sealed partial class DeskAlertsBackfill(IServiceScopeFactory scopes, ILogger<DeskAlertsBackfill> logger) : BackgroundService
{
    /// <inheritdoc />
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        try
        {
            await using var scope = scopes.CreateAsyncScope();
            await scope.ServiceProvider.GetRequiredService<DeskAlerts>().TryTurnOnForAccountAsync(stoppingToken).ConfigureAwait(false);
        }
        catch (Exception e) when (e is not OperationCanceledException)
        {
            LogBackfillFailed(e);
        }
    }

    [LoggerMessage(Level = LogLevel.Warning, Message = "Could not turn on the handoff alerts for the Desk users that were linked before.")]
    private partial void LogBackfillFailed(Exception failure);
}
