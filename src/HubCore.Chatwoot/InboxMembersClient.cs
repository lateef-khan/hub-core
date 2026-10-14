using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>Who is a member of an inbox, through the Application API.</summary>
public sealed class InboxMembersClient
{
    private readonly ChatwootConnection connection;

    internal InboxMembersClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>Adds members to an inbox and keeps the others. Needs an administrator's token.</summary>
    /// <param name="request">The inbox and the users.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The inbox's members now.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public async Task<IReadOnlyList<Agent>> AddAsync(AddInboxMembersRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        var members = await connection.SendAsync<PayloadEnvelope<IReadOnlyList<Agent>>>(
                HttpMethod.Post, connection.Account("inbox_members"), request, ChatwootCredential.Application, cancellationToken)
            .ConfigureAwait(false);

        return members.Payload ?? [];
    }
}
