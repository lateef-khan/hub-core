using System.Globalization;

using HubCore.Desk;
using HubCore.Launcher;

using Microsoft.Extensions.Options;

namespace HubCore.ErpSignIn;

/// <summary>
/// One pass over the Desk account. Turning an ERP user off locks them out of the Hub and out of new Desk sign-ins at once,
/// but their Desk user stays in the account, and an open Desk session can last as long as Chatwoot lets it. So each member
/// of the account that a Person holds through a Desk Linked user is checked against the ERP: when the ERP user is off,
/// missing, or no longer holds <see cref="DeskSweepOptions.Role"/>, the Desk user leaves the account (Chatwoot drops their
/// inbox memberships) and the Linked user is marked not ready. A Person who gets the role back is put in the account again by
/// <see cref="LinkPerson"/> on their next Desk open. Administrators and staff no Person holds are left alone.
/// </summary>
internal sealed partial class DeskSweep(
    DeskUsers desk,
    ILinkedUserStore links,
    ErpUsers erp,
    IOptions<DeskSweepOptions> options,
    ILogger<DeskSweep> logger)
{
    /// <summary>Checks every member and takes out those who may no longer use the Desk.</summary>
    /// <param name="cancellationToken">Cancels the pass.</param>
    /// <returns>The ids of the Desk users taken out of the account.</returns>
    public async Task<IReadOnlyList<int>> RunAsync(CancellationToken cancellationToken)
    {
        var removed = new List<int>();

        foreach (var userId in await desk.MembersAsync(cancellationToken).ConfigureAwait(false))
        {
            var link = await links.FindByExternalIdAsync(HubApps.Desk, userId.ToString(CultureInfo.InvariantCulture), cancellationToken)
                .ConfigureAwait(false);

            if (link is null || !Guid.TryParse(link.PersonId, out var personId))
            {
                continue;
            }

            try
            {
                if (await MayUseDeskAsync(personId, cancellationToken).ConfigureAwait(false))
                {
                    continue;
                }

                // Marked first: a failed leave is then tried again at the next pass, because the user is still a member.
                if (link.Ready)
                {
                    await links.SaveAsync(link with { Ready = false }, cancellationToken).ConfigureAwait(false);
                }

                await desk.LeaveAccountAsync(userId, cancellationToken).ConfigureAwait(false);
                removed.Add(userId);
            }
            catch (HttpRequestException refused)
            {
                // The ERP or the Desk could not answer: nobody is taken out on a guess.
                LogSkipped(refused, userId);
            }
        }

        return removed;
    }

    private async Task<bool> MayUseDeskAsync(Guid personId, CancellationToken cancellationToken)
        => await erp.FindByPersonIdAsync(personId, cancellationToken).ConfigureAwait(false) is { Enabled: true } user
            && user.Roles.Contains(options.Value.Role, StringComparer.Ordinal);

    [LoggerMessage(Level = LogLevel.Warning, Message = "Could not check or remove Desk user {UserId}; the next pass tries again.")]
    private partial void LogSkipped(Exception failure, int userId);
}
