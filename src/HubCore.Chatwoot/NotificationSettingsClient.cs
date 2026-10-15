using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>
/// The notification settings of the user the client acts as, in <see cref="ChatwootOptions.AccountId"/>, through the
/// Application API.
/// </summary>
public sealed class NotificationSettingsClient
{
    private readonly ChatwootConnection connection;

    internal NotificationSettingsClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>Reads the settings.</summary>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The settings.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<NotificationSettings> GetAsync(CancellationToken cancellationToken = default)
        => connection.SendAsync<NotificationSettings>(
            HttpMethod.Get, connection.Account("notification_settings"), body: null, ChatwootCredential.Application, cancellationToken);

    /// <summary>
    /// Sets the settings. Chatwoot replaces both lists, so read first and send every flag to keep.
    /// </summary>
    /// <param name="request">The flags.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The settings as they are now.</returns>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task<NotificationSettings> UpdateAsync(UpdateNotificationSettingsRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync<NotificationSettings>(
            HttpMethod.Patch,
            connection.Account("notification_settings"),
            new { NotificationSettings = request },
            ChatwootCredential.Application,
            cancellationToken);
    }
}
