using Microsoft.Extensions.Hosting;

namespace HubCore.Launcher;

/// <summary>
/// Stops the host before anything starts when two Linked apps share an id, or one uses the Desk's: tiles, sign-ins and
/// Linked users are keyed by that id. It also stops when one user group holds apps of different kinds: they share one
/// user, so they must make and turn it off the same way.
/// </summary>
internal sealed class LinkedAppCheck(IServiceScopeFactory scopes) : IHostedLifecycleService
{
    public async Task StartingAsync(CancellationToken cancellationToken)
    {
        var scope = scopes.CreateAsyncScope();

        await using (scope.ConfigureAwait(false))
        {
            var apps = scope.ServiceProvider.GetServices<ILinkedApp>().ToList();
            var ids = apps.Select(app => app.App).ToList();

            var problems = ids
                .Where(id => id == HubApps.Desk)
                .Distinct(StringComparer.Ordinal)
                .Select(id => $"Hub Core: Linked app id \"{id}\" is reserved for the Desk.")
                .Concat(ids
                    .Where(id => id != HubApps.Desk)
                    .GroupBy(id => id, StringComparer.Ordinal)
                    .Where(group => group.Count() > 1)
                    .Select(group => $"Hub Core: Linked app id \"{group.Key}\" is used twice."))
                .Concat(apps
                    .Where(app => app.UserGroup is not null)
                    .GroupBy(app => app.UserGroup!, StringComparer.Ordinal)
                    .Where(group => group.Select(app => app.GetType()).Distinct().Count() > 1)
                    .Select(group =>
                        $"Hub Core: Linked apps {string.Join(", ", group.Select(app => $"\"{app.App}\""))} share user group \"{group.Key}\" but are different kinds of app."))
                .ToList();

            if (problems.Count > 0)
            {
                throw new InvalidOperationException(string.Join(Environment.NewLine, problems));
            }
        }
    }

    public Task StartAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    public Task StartedAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    public Task StoppingAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    public Task StopAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    public Task StoppedAsync(CancellationToken cancellationToken) => Task.CompletedTask;
}
