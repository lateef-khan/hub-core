using System.Security.Claims;

using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Caching.Hybrid;
using Microsoft.Extensions.Options;

namespace HubCore.Access;

/// <summary>Adds one <see cref="ErpAccessClaims.PermissionClaimType"/> claim per Permission the signed-in Person holds.</summary>
internal sealed class ErpAccessClaimsTransformation<TPermission>(
    IServiceScopeFactory scopes,
    HybridCache cache,
    IOptions<ErpAccessOptions<TPermission>> options) : IClaimsTransformation
    where TPermission : struct, Enum
{
    private static readonly string[] Tags = [ErpAccessCache.Tag];

    /// <inheritdoc />
    public async Task<ClaimsPrincipal> TransformAsync(ClaimsPrincipal principal)
    {
        ArgumentNullException.ThrowIfNull(principal);

        if (principal.Identities.Any(identity => identity.AuthenticationType == ErpAccessClaims.IdentityType)
            || !Guid.TryParse(principal.FindFirstValue(ClaimTypes.NameIdentifier), out var personId))
        {
            return principal;
        }

        var access = await cache.GetOrCreateAsync(
            ErpAccessCache.KeyOf(personId),
            (scopes, personId),
            static async (state, cancellationToken) =>
            {
                await using var scope = state.scopes.CreateAsyncScope();
                var resolver = scope.ServiceProvider.GetRequiredService<ErpAccessResolver<TPermission>>();
                return await resolver.ResolveAsync(state.personId, cancellationToken).ConfigureAwait(false);
            },
            new HybridCacheEntryOptions { Expiration = options.Value.CacheLifetime },
            Tags).ConfigureAwait(false);

        Claim[] claims = access.Banned
            ? [new Claim(ErpAccessClaims.BannedClaimType, "true")]
            : [.. access.Held.Select(permission => new Claim(ErpAccessClaims.PermissionClaimType, PermissionKeys<TPermission>.KeyOf(permission)))];

        principal.AddIdentity(new ClaimsIdentity(claims, ErpAccessClaims.IdentityType, ClaimTypes.Name, ClaimTypes.Role));

        return principal;
    }
}
