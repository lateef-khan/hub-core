using HubCore.ErpSignIn;

using Microsoft.Extensions.Options;

namespace HubCore.Access;

/// <summary>A Person's access, read from their ERP user: a turned-off or missing user is banned, and their roles give the Permissions.</summary>
internal sealed class ErpAccessResolver<TPermission>(ErpAccessReader erp, IOptions<ErpAccessOptions<TPermission>> options)
    where TPermission : struct, Enum
{
    public async ValueTask<PersonAccess<TPermission>> ResolveAsync(Guid personId, CancellationToken cancellationToken)
    {
        var access = await erp.ReadAsync(personId, cancellationToken).ConfigureAwait(false);

        if (access.Banned)
        {
            return new PersonAccess<TPermission>(Banned: true, []);
        }

        var roles = options.Value.Roles;
        var held = access.Roles
            .Select(role => roles.TryGetValue(role, out var permission) ? permission : (TPermission?)null)
            .OfType<TPermission>()
            .ToHashSet();

        return new PersonAccess<TPermission>(Banned: false, [.. PermissionKeys<TPermission>.All.Where(held.Contains)]);
    }
}
