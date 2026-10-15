using System.Globalization;

using HubCore.Desk;

namespace HubCore.Launcher;

/// <summary>Signs a Person in to the Desk with the one-time link Chatwoot's Platform API makes.</summary>
internal sealed class DeskAppSignIn(DeskUsers deskUsers)
{
    /// <summary>Makes a one-time link that signs the Desk Linked user in to the Desk.</summary>
    /// <param name="linkedUser">The caller's own ready Desk Linked user.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The link, or <see langword="null"/> when the Linked user's id is not a Desk user id.</returns>
    public async Task<Uri?> SignInUrlAsync(LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(linkedUser);

        return int.TryParse(linkedUser.ExternalId, NumberStyles.None, CultureInfo.InvariantCulture, out var userId)
            ? await deskUsers.SignInLinkAsync(userId, cancellationToken).ConfigureAwait(false)
            : null;
    }
}
