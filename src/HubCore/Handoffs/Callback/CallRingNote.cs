using System.Globalization;

using HubCore.Desk;

namespace HubCore.Handoffs.Callback;

/// <summary>
/// The private note that tells staff a Visitor who asked for a person is on the phone. The Desk reads each
/// <c>(mention://user/{id}/{name})</c> and <c>(mention://team/{id}/{name})</c> in a private note and notifies the
/// people it names.
/// </summary>
internal static class CallRingNote
{
    /// <summary>Writes the note.</summary>
    /// <param name="outbound">Whether staff placed the call.</param>
    /// <param name="number">The Visitor's number, as people read it.</param>
    /// <param name="code">The Visitor's code, the conversation's display id.</param>
    /// <param name="mentions">What <see cref="Mention(DeskStaffMember)"/> and <see cref="Mention(DeskTeam)"/> wrote.</param>
    /// <returns>The note.</returns>
    public static string Write(bool outbound, string number, int code, IReadOnlyList<string> mentions)
    {
        var line = outbound
            ? string.Create(CultureInfo.InvariantCulture, $"📞 Calling {number} now — code {code}.")
            : string.Create(CultureInfo.InvariantCulture, $"📞 {number} is calling now — code {code}.");

        return mentions.Count == 0 ? line : $"{line} {string.Join(' ', mentions)}";
    }

    /// <summary>A mention of one member of staff.</summary>
    /// <param name="staff">Who to notify.</param>
    /// <returns>The mention, as the Desk's own editor writes it.</returns>
    public static string Mention(DeskStaffMember staff)
    {
        ArgumentNullException.ThrowIfNull(staff);

        return string.Create(CultureInfo.InvariantCulture, $"[@{staff.Name}](mention://user/{staff.Id}/{Uri.EscapeDataString(staff.Name)})");
    }

    /// <summary>A mention of a team, which notifies each member.</summary>
    /// <param name="team">Who to notify.</param>
    /// <returns>The mention, as the Desk's own editor writes it.</returns>
    public static string Mention(DeskTeam team)
    {
        ArgumentNullException.ThrowIfNull(team);

        return string.Create(CultureInfo.InvariantCulture, $"[@{team.Name}](mention://team/{team.Id}/{Uri.EscapeDataString(team.Name)})");
    }
}
