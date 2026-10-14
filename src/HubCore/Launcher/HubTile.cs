namespace HubCore.Launcher;

/// <summary>One app on the Launcher.</summary>
/// <param name="Id">The tile's short name, such as <c>chat</c>, <c>desk</c> or a Linked app's id.</param>
/// <param name="Name">The label shown on the tile.</param>
/// <param name="Url">Where the tile opens.</param>
/// <param name="OpensInNewTab">
/// Whether the tile opens <paramref name="Url"/> in a new browser tab instead of a frame in the Launcher, as an app the
/// Hub cannot sign the Person in to does.
/// </param>
public sealed record HubTile(string Id, string Name, string Url, bool OpensInNewTab = false);
