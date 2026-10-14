using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>Teams, through the Application API.</summary>
public sealed class TeamsClient
{
    private readonly ChatwootConnection connection;

    internal TeamsClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>Every team in the account. An agent bot's token cannot list them.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The teams.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<IReadOnlyList<Team>> ListAsync(CancellationToken cancellationToken = default)
        => connection.SendAsync<IReadOnlyList<Team>>(
            HttpMethod.Get, connection.Account("teams"), body: null, ChatwootCredential.Application, cancellationToken);
}
