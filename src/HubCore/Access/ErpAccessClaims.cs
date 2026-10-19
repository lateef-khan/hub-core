using System.Collections.Frozen;
using System.Security.Claims;

namespace HubCore.Access;

/// <summary>The claims <c>AddErpAccess</c> puts on a signed-in Person, and how to read them back.</summary>
public static class ErpAccessClaims
{
    /// <summary>The claim identity <c>AddErpAccess</c> adds; only its claims count.</summary>
    public const string IdentityType = "hub-access";

    /// <summary>
    /// One claim of this type per Permission held, its value the Permission's key: the member's
    /// <c>[JsonStringEnumMemberName]</c> name when it has one, its name otherwise.
    /// </summary>
    public const string PermissionClaimType = "hub:permission";

    /// <summary>The claim a banned Person gets instead of any Permission.</summary>
    public const string BannedClaimType = "hub:banned";

    /// <summary>Whether the ERP user of this Person is turned off or gone. Pass it to <c>UseErpSignInOnApi</c>.</summary>
    /// <param name="user">The signed-in principal, after the claims transformation.</param>
    /// <returns><see langword="true"/> for a banned Person.</returns>
    public static bool IsBanned(ClaimsPrincipal user)
    {
        ArgumentNullException.ThrowIfNull(user);

        return user.HasClaim(BannedClaimType, "true");
    }

    /// <summary>The Permissions a Person holds.</summary>
    /// <typeparam name="TPermission">The company's Permissions.</typeparam>
    /// <param name="user">The signed-in principal, after the claims transformation.</param>
    /// <returns>The Permissions; none for a banned or signed-out Person.</returns>
    public static IReadOnlySet<TPermission> PermissionsOf<TPermission>(ClaimsPrincipal? user)
        where TPermission : struct, Enum
    {
        if (user is null)
        {
            return FrozenSet<TPermission>.Empty;
        }

        return user.Identities
            .Where(identity => identity.AuthenticationType == IdentityType)
            .SelectMany(identity => identity.FindAll(PermissionClaimType))
            .Select(claim => PermissionKeys<TPermission>.TryParse(claim.Value, out var permission) ? permission : (TPermission?)null)
            .OfType<TPermission>()
            .ToHashSet();
    }

    /// <summary>The authorization policy that asks for one Permission.</summary>
    /// <typeparam name="TPermission">The company's Permissions.</typeparam>
    /// <param name="permission">The Permission.</param>
    /// <returns>The policy's name.</returns>
    public static string PolicyOf<TPermission>(TPermission permission)
        where TPermission : struct, Enum
        => $"permission:{PermissionKeys<TPermission>.KeyOf(permission)}";
}
