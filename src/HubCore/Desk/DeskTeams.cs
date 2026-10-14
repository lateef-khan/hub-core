using HubCore.Chatwoot;

namespace HubCore.Desk;

/// <summary>Lists the Desk's teams, as the service user: the bot token cannot list them.</summary>
internal sealed class DeskTeams([FromKeyedServices(DeskIdentities.Service)] ChatwootClient service)
{
    /// <summary>Every team.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>Each team's id, name, and description.</returns>
    public async Task<IReadOnlyList<DeskTeam>> ListAsync(CancellationToken cancellationToken)
        => [.. (await service.Teams.ListAsync(cancellationToken).ConfigureAwait(false)).Select(DeskTeam.Of)];
}
