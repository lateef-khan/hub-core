using HubCore.Access;

namespace Microsoft.AspNetCore.Builder;

/// <summary>How a route asks for a Permission.</summary>
public static class PermissionEndpointExtensions
{
    /// <summary>Lets in only a Caller who holds <paramref name="permission"/>.</summary>
    /// <typeparam name="TBuilder">The route's builder.</typeparam>
    /// <typeparam name="TPermission">The company's Permissions.</typeparam>
    /// <param name="builder">The route.</param>
    /// <param name="permission">The Permission the Caller must hold.</param>
    /// <returns>The same route.</returns>
    public static TBuilder RequirePermission<TBuilder, TPermission>(this TBuilder builder, TPermission permission)
        where TBuilder : IEndpointConventionBuilder
        where TPermission : struct, Enum
        => builder.RequireAuthorization(ErpAccessClaims.PolicyOf(permission));

    /// <summary>Lets in a Caller who holds any one of <paramref name="permissions"/>.</summary>
    /// <typeparam name="TBuilder">The route's builder.</typeparam>
    /// <typeparam name="TPermission">The company's Permissions.</typeparam>
    /// <param name="builder">The route.</param>
    /// <param name="permissions">The Permissions, any of which will do.</param>
    /// <returns>The same route.</returns>
    public static TBuilder RequireAnyPermission<TBuilder, TPermission>(this TBuilder builder, params TPermission[] permissions)
        where TBuilder : IEndpointConventionBuilder
        where TPermission : struct, Enum
        => builder.RequireAuthorization(policy =>
            policy.RequireAssertion(context => ErpAccessClaims.PermissionsOf<TPermission>(context.User).Overlaps(permissions)));
}
