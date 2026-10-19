using System.Security.Claims;

using HubCore.ErpSignIn;

using Microsoft.Extensions.Options;

namespace HubCore.Access;

/// <summary><c>GET /v1/me</c>, the one <c>/v1</c> route a banned Caller still reaches.</summary>
internal static class MeEndpoints
{
    public static IEndpointRouteBuilder MapMe<TPermission>(this IEndpointRouteBuilder endpoints)
        where TPermission : struct, Enum
    {
        endpoints.MapGet(HubRoutes.MePattern, GetAsync<TPermission>)
            .WithName("getMe")
            .WithTags("Access")
            .Produces<Me>()
            .Produces(StatusCodes.Status401Unauthorized);

        return endpoints;
    }

    private static async Task<IResult> GetAsync<TPermission>(
        HttpContext http,
        ErpUsers users,
        IOptions<ErpAccessOptions<TPermission>> options,
        CancellationToken cancellationToken)
        where TPermission : struct, Enum
    {
        if (!Guid.TryParse(http.User.FindFirstValue(ClaimTypes.NameIdentifier), out var id))
        {
            return TypedResults.Unauthorized();
        }

        // Gone from the ERP is banned, not signed out: a 401 would send the page through the ERP,
        // which still has a session and signs them straight back in, round and round.
        if (await users.FindByPersonIdAsync(id, cancellationToken).ConfigureAwait(false) is not { } person)
        {
            return TypedResults.Ok(new Me(id, string.Empty, string.Empty, Banned: true, [], Agent: null));
        }

        var held = ErpAccessClaims.PermissionsOf<TPermission>(http.User);
        IReadOnlyList<TPermission> ordered = [.. PermissionKeys<TPermission>.All.Where(held.Contains)];

        return TypedResults.Ok(new Me(
            id,
            person.FullName,
            person.Email,
            ErpAccessClaims.IsBanned(http.User),
            [.. ordered.Select(PermissionKeys<TPermission>.KeyOf)],
            options.Value.AgentOf(ordered) is { } agent ? PermissionKeys<TPermission>.KeyOf(agent) : null));
    }
}
