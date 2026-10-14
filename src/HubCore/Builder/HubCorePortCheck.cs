using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

namespace HubCore.Builder;

/// <summary>Stops the host before anything starts when an added feature's port is not registered.</summary>
internal sealed class HubCorePortCheck(HubCoreRegistry registry, IServiceProviderIsService services) : IHostedLifecycleService
{
    public Task StartingAsync(CancellationToken cancellationToken)
    {
        var problems = registry.Ports
            .Where(required => required.WhenFeature is null || registry.HasFeature(required.WhenFeature))
            .Where(required => !services.IsService(required.Port))
            .Select(required => required.Problem)
            .ToList();

        return problems.Count == 0
            ? Task.CompletedTask
            : throw new InvalidOperationException(string.Join(Environment.NewLine, problems));
    }

    public Task StartAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    public Task StartedAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    public Task StoppingAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    public Task StopAsync(CancellationToken cancellationToken) => Task.CompletedTask;

    public Task StoppedAsync(CancellationToken cancellationToken) => Task.CompletedTask;
}
