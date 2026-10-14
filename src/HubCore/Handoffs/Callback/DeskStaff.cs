using System.Globalization;

using HubCore.Launcher;

namespace HubCore.Handoffs.Callback;

/// <summary>
/// Finds the Desk user behind a phone line: the line's owner in the Phone System, matched by email to a Person, then
/// that Person's ready Desk link.
/// </summary>
internal sealed class DeskStaff(IPhoneSystem phone, IPersonDirectory people, ILinkedUserStore links)
{
    /// <summary>The app the Desk link is stored under.</summary>
    public const string LinkedApp = HubApps.Desk;

    /// <summary>The member of staff whose line it is.</summary>
    /// <param name="line">The staff line in the call.</param>
    /// <param name="cancellationToken">Cancels the reads.</param>
    /// <returns>The member, or <see langword="null"/> when the line has no owner, the owner is no Person, or the Person has no ready Desk link.</returns>
    public async Task<DeskStaffMember?> FindAsync(PhoneLine line, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(line);

        if (await phone.FindLineOwnerEmailAsync(line.LineId, cancellationToken).ConfigureAwait(false) is not { Length: > 0 } email
            || await people.FindByEmailAsync(email, cancellationToken).ConfigureAwait(false) is not { } person
            || await links.GetAsync(person.Id, LinkedApp, cancellationToken).ConfigureAwait(false) is not { Ready: true } link
            || !int.TryParse(link.ExternalId, NumberStyles.None, CultureInfo.InvariantCulture, out var id))
        {
            return null;
        }

        return new DeskStaffMember(id, person.Name, person.Email);
    }
}
