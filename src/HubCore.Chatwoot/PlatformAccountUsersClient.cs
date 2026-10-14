using System.Globalization;

using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>Users' membership of the account in <see cref="ChatwootOptions.AccountId"/>, through the Platform API.</summary>
public sealed class PlatformAccountUsersClient
{
    private readonly ChatwootConnection connection;

    internal PlatformAccountUsersClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>
    /// Adds a user to the account with a role. On a member it answers the same and sets the role again.
    /// </summary>
    /// <param name="request">The user and the role.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The membership.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    /// <exception cref="InvalidOperationException"><see cref="ChatwootOptions.PlatformToken"/> is not set.</exception>
    public Task<AccountUser> CreateAsync(CreateAccountUserRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<AccountUser>(HttpMethod.Post, Route, request, ChatwootCredential.Platform, cancellationToken);
    }

    /// <summary>Takes a user out of the account.</summary>
    /// <param name="request">The user.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    /// <exception cref="InvalidOperationException"><see cref="ChatwootOptions.PlatformToken"/> is not set.</exception>
    public Task DeleteAsync(DeleteAccountUserRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync(HttpMethod.Delete, Route, request, ChatwootCredential.Platform, cancellationToken);
    }

    private string Route => connection.Platform(string.Create(CultureInfo.InvariantCulture, $"accounts/{connection.AccountId}/account_users"));
}
