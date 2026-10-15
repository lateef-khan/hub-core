using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>The profile of the user the client acts as, through the Application API.</summary>
public sealed class ProfileClient
{
    private readonly ChatwootConnection connection;

    internal ProfileClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>Reads the profile.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The profile.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<Profile> GetAsync(CancellationToken cancellationToken = default)
        => connection.SendAsync<Profile>(
            HttpMethod.Get, connection.Api("profile"), body: null, ChatwootCredential.Application, cancellationToken);

    /// <summary>Changes the profile.</summary>
    /// <param name="request">The changes.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The profile as it is now.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<Profile> UpdateAsync(UpdateProfileRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<Profile>(
            HttpMethod.Put, connection.Api("profile"), new { Profile = request }, ChatwootCredential.Application, cancellationToken);
    }
}
