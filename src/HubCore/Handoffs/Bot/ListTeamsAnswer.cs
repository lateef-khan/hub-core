using HubCore.Desk;

namespace HubCore.Handoffs.Bot;

/// <summary>What <c>list_teams</c> tells the model.</summary>
/// <param name="Teams">Every team, with the description the model picks a team by.</param>
internal sealed record ListTeamsAnswer(IReadOnlyList<DeskTeam> Teams);
