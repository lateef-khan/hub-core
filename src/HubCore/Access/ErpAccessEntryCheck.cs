using AgentCore.Application.Configuration.Schema;

using Microsoft.Extensions.Options;

namespace HubCore.Access;

/// <summary>Fails the start when a Permission runs an AgentCore entry the document does not declare.</summary>
internal sealed class ErpAccessEntryCheck<TPermission>(IServiceProvider services, IOptions<ErpAccessOptions<TPermission>> options) : IHostedService
    where TPermission : struct, Enum
{
    /// <inheritdoc />
    public Task StartAsync(CancellationToken cancellationToken)
    {
        var configuration = services.GetRequiredService<AgentCoreConfiguration>();

        var missing = options.Value.Entries.Values.Distinct().Where(entry => !configuration.Entries.ContainsKey(entry)).ToList();

        return missing.Count == 0
            ? Task.CompletedTask
            : throw new InvalidOperationException(
                $"AgentCore's document declares no entry named {string.Join(", ", missing)}, which a Permission runs. "
                + "Add it under entries:.");
    }

    /// <inheritdoc />
    public Task StopAsync(CancellationToken cancellationToken) => Task.CompletedTask;
}
