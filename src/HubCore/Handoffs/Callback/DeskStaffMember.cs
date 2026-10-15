namespace HubCore.Handoffs.Callback;

/// <summary>A member of staff in the Desk.</summary>
/// <param name="Id">The member's Desk user id.</param>
/// <param name="Name">The name staff go by in a mention.</param>
/// <param name="Email">The member's email.</param>
internal sealed record DeskStaffMember(int Id, string Name, string Email);
