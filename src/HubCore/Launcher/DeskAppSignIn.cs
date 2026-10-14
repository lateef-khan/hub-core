using System.Globalization;

using HubCore.Desk;

namespace HubCore.Launcher;

/// <summary>Signs a Person in to the Desk with the one-time link Chatwoot's Platform API makes.</summary>
internal sealed class DeskAppSignIn(DeskUsers deskUsers) : IHubAppSignIn
{
    /// <inheritdoc />
    public string App => HubApps.Desk;

    /// <inheritdoc />
    public async Task<Uri?> SignInUrlAsync(LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(linkedUser);

        return int.TryParse(linkedUser.ExternalId, NumberStyles.None, CultureInfo.InvariantCulture, out var userId)
            ? await deskUsers.SignInLinkAsync(userId, cancellationToken).ConfigureAwait(false)
            : null;
    }
}
