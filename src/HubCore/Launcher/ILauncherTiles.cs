using System.Security.Claims;

namespace HubCore.Launcher;

/// <summary>The Implementation's own Launcher tiles, drawn after Hub Core's, such as a settings page.</summary>
public interface ILauncherTiles
{
    /// <summary>Lists the Implementation's tiles for a signed-in Person.</summary>
    /// <param name="principal">The Person, as the Implementation signed them in.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The tiles, in the order they are drawn; empty for none.</returns>
    ValueTask<IReadOnlyList<HubTile>> ListAsync(ClaimsPrincipal principal, CancellationToken cancellationToken);
}
