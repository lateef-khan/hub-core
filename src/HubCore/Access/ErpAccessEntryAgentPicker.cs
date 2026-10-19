using System.Security.Claims;

using Microsoft.Extensions.Options;

namespace HubCore.Access;

/// <summary>
/// The strongest Agent the Caller's Permissions hold. It runs before a phone webhook's signature check, so it only reads
/// the claims the claims transformation put on the Caller.
/// </summary>
internal sealed class ErpAccessEntryAgentPicker<TPermission>(IOptions<ErpAccessOptions<TPermission>> options) : IEntryAgentPicker
    where TPermission : struct, Enum
{
    /// <inheritdoc />
    public ValueTask<string?> PickAsync(ClaimsPrincipal principal, CancellationToken cancellationToken)
        => ValueTask.FromResult(
            options.Value.AgentOf(ErpAccessClaims.PermissionsOf<TPermission>(principal)) is { } agent
                ? options.Value.Entries[agent]
                : null);
}
