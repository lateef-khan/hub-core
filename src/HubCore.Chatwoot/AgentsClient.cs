using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>The account's members, through the Application API.</summary>
public sealed class AgentsClient
{
    private readonly ChatwootConnection connection;

    internal AgentsClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>Every member of the account, agents and administrators.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The members.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<IReadOnlyList<Agent>> ListAsync(CancellationToken cancellationToken = default)
        => connection.SendAsync<IReadOnlyList<Agent>>(
            HttpMethod.Get, connection.Account("agents"), body: null, ChatwootCredential.Application, cancellationToken);
}
