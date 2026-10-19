namespace HubCore.Access;

/// <summary>Who the Caller is and what they may do, for the web app to draw only what is allowed.</summary>
/// <param name="Id">Their Person id: the <c>frappe</c> Social Logins row of their ERP user.</param>
/// <param name="Name">Their name, as the ERP has it.</param>
/// <param name="Email">Their email, as the ERP has it.</param>
/// <param name="Banned">Whether their ERP user is turned off or gone. A banned Caller holds nothing.</param>
/// <param name="Permissions">What they hold, the strongest first, as the Permissions' keys: a member's <c>[JsonStringEnumMemberName]</c> name when it has one, its name otherwise.</param>
/// <param name="Agent">The key of the Permission that runs the Agent they get, or <see langword="null"/>.</param>
internal sealed record Me(Guid Id, string Name, string Email, bool Banned, IReadOnlyList<string> Permissions, string? Agent);
