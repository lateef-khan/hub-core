namespace HubCore.Access;

/// <summary>What one Person may do: what the ERP says, with the roles turned into Permissions.</summary>
/// <param name="Banned">Whether their ERP user is turned off or gone.</param>
/// <param name="Held">The Permissions their ERP roles give, the strongest first; none when banned.</param>
internal sealed record PersonAccess<TPermission>(bool Banned, IReadOnlyList<TPermission> Held);
