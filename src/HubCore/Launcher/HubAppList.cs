namespace HubCore.Launcher;

/// <summary>The tiles a Person's Launcher shows, in the order they are drawn.</summary>
/// <param name="Tiles">One entry per app the Person may open.</param>
internal sealed record HubAppList(IReadOnlyList<HubTile> Tiles);
