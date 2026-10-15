using System.Globalization;

using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>Users, through the Platform API.</summary>
public sealed class PlatformUsersClient
{
    private readonly ChatwootConnection connection;

    internal PlatformUsersClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>
    /// Creates a user. When a user with the email exists, Chatwoot answers with that user and leaves
    /// its password as it is.
    /// </summary>
    /// <param name="request">The user.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    /// <exception cref="InvalidOperationException"><see cref="ChatwootOptions.PlatformToken"/> is not set.</exception>
    public Task<User> CreateAsync(CreateUserRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<User>(HttpMethod.Post, connection.Platform("users"), request, ChatwootCredential.Platform, cancellationToken);
    }

    /// <summary>Asks for a one-time sign-in link for a user.</summary>
    /// <param name="userId">The user's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The link.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    /// <exception cref="InvalidOperationException"><see cref="ChatwootOptions.PlatformToken"/> is not set.</exception>
    public Task<SsoLink> LoginAsync(int userId, CancellationToken cancellationToken = default)
        => connection.SendAsync<SsoLink>(
            HttpMethod.Get,
            connection.Platform(string.Create(CultureInfo.InvariantCulture, $"users/{userId}/login")),
            body: null,
            ChatwootCredential.Platform,
            cancellationToken);

    /// <summary>
    /// Asks for the access token of a user the Platform App made, so a call can be made as that user. Chatwoot
    /// answers with the token the user already has.
    /// </summary>
    /// <param name="userId">The user's id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The token.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call, such as for a user the Platform App did not make.</exception>
    /// <exception cref="InvalidOperationException"><see cref="ChatwootOptions.PlatformToken"/> is not set.</exception>
    public Task<UserToken> TokenAsync(int userId, CancellationToken cancellationToken = default)
        => connection.SendAsync<UserToken>(
            HttpMethod.Post,
            connection.Platform(string.Create(CultureInfo.InvariantCulture, $"users/{userId}/token")),
            body: null,
            ChatwootCredential.Platform,
            cancellationToken);
}
