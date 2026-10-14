using HubCore.Chatwoot.Models;

namespace HubCore.Desk;

/// <summary>One team of the Desk.</summary>
/// <param name="Id">The team's id.</param>
/// <param name="Name">What staff call the team.</param>
/// <param name="Description">What the team handles, which the Agent picks the team by.</param>
internal sealed record DeskTeam(int Id, string Name, string Description)
{
    /// <summary>Reads a team; a name or description Chatwoot leaves out reads as empty.</summary>
    /// <param name="team">The team as Chatwoot shows it.</param>
    /// <returns>The team.</returns>
    public static DeskTeam Of(Team team)
    {
        ArgumentNullException.ThrowIfNull(team);

        return new DeskTeam(team.Id, team.Name ?? string.Empty, team.Description ?? string.Empty);
    }
}
