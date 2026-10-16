using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;

namespace HubCore.ErpSignIn;

/// <summary>Runs <see cref="DeskSweep"/> at start and then every <see cref="DeskSweepOptions.Interval"/>. A failed pass is logged and never stops the host.</summary>
internal sealed partial class DeskSweepService(
    IServiceScopeFactory scopes,
    IOptions<DeskSweepOptions> options,
    TimeProvider clock,
    ILogger<DeskSweepService> logger) : BackgroundService
{
    /// <inheritdoc />
    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        using var timer = new PeriodicTimer(options.Value.Interval, clock);

        do
        {
            try
            {
                await using var scope = scopes.CreateAsyncScope();
                var removed = await scope.ServiceProvider.GetRequiredService<DeskSweep>().RunAsync(stoppingToken).ConfigureAwait(false);

                if (removed.Count > 0)
                {
                    LogRemoved(removed.Count);
                }
            }
            catch (Exception e) when (e is not OperationCanceledException)
            {
                LogFailed(e);
            }
        }
        while (await timer.WaitForNextTickAsync(stoppingToken).ConfigureAwait(false));
    }

    [LoggerMessage(Level = LogLevel.Information, Message = "The Desk sweep took {Count} Desk user(s) out of the account.")]
    private partial void LogRemoved(int count);

    [LoggerMessage(Level = LogLevel.Warning, Message = "The Desk sweep failed; the next pass tries again.")]
    private partial void LogFailed(Exception failure);
}
