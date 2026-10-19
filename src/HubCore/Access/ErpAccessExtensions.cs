using HubCore;
using HubCore.Access;
using HubCore.Builder;
using HubCore.ErpSignIn;
using HubCore.Launcher;

using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authorization;
using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Options;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the access model on top of the ERP sign-in.</summary>
public static class ErpAccessExtensions
{
    internal const string Feature = "ErpAccess";

    private const string HostPrefix = "__Host-";

    /// <summary>
    /// Gives each signed-in Person the Permissions their ERP roles mean (<see cref="ErpAccessOptions{TPermission}.Roles"/>), as
    /// claims, and trusts the ERP's answer for <see cref="ErpAccessOptions{TPermission}.CacheLifetime"/>. A Person whose ERP
    /// user is off or missing is banned and holds nothing. It adds a policy per Permission
    /// (<see cref="ErpAccessClaims.PolicyOf{TPermission}"/>, asked for with <c>RequirePermission</c>), <c>GET /v1/me</c>
    /// (<see cref="HubRoutes.MePattern"/>, which a banned Person may still call), and, unless the host registers its own
    /// <c>UseEntryAgentPicker</c>, the picker that runs the strongest Agent the Person holds
    /// (<see cref="ErpAccessOptions{TPermission}.Entries"/>). It adds the ERP sign-in and the cache for you, so
    /// <c>AddErpSignIn</c> is only needed to set the sign-in's own options, in either order. The host puts
    /// <c>app.UseErpSignInOnApi(ErpAccessClaims.IsBanned)</c> in its pipeline, so a banned Person is shut out of the API.
    /// Where the ERP is on https, the session cookie gets the <c>__Host-</c> prefix and is sent only over https.
    /// </summary>
    /// <typeparam name="TPermission">The company's Permissions, one enum member each, the strongest first.</typeparam>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="configure">Sets the company's roles, entries, cookie name and client id.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddErpAccess<TPermission>(this IHubCoreBuilder builder, Action<ErpAccessOptions<TPermission>> configure)
        where TPermission : struct, Enum
    {
        ArgumentNullException.ThrowIfNull(builder);
        ArgumentNullException.ThrowIfNull(configure);

        builder.AddErpSignIn().AddCache();

        if (!builder.TryAddFeature(Feature))
        {
            throw new InvalidOperationException("Hub Core: AddErpAccess was called twice. A host has one set of Permissions.");
        }

        var services = builder.Services;

        services.AddOptions<ErpAccessOptions<TPermission>>()
            .Configure(configure)
            .Validate(Validate, "Hub Core: ErpAccess names an undefined Permission, leaves a role or an entry blank, or sets a CacheLifetime of zero or less.")
            .ValidateOnStart();

        // The company's names go into the sign-in once every other setting is in, so the order of the calls does not matter.
        services.AddOptions<ErpSignInOptions>()
            .PostConfigure<IOptions<ErpAccessOptions<TPermission>>>((erp, access) => ApplyToSignIn(erp, access.Value));
        services.AddOptions<AuthorizationOptions>()
            .Configure<IOptions<ErpAccessOptions<TPermission>>>((authorization, access) => AddPolicies(authorization, access.Value));

        services.AddScoped<ErpAccessResolver<TPermission>>();
        services.AddSingleton<IClaimsTransformation, ErpAccessClaimsTransformation<TPermission>>();
        services.TryAddScoped<IEntryAgentPicker, ErpAccessEntryAgentPicker<TPermission>>();
        services.TryAddEnumerable(ServiceDescriptor.Singleton<IHostedService, ErpAccessEntryCheck<TPermission>>());

        return builder.MapRoutes(endpoints => endpoints.MapMe<TPermission>());
    }

    private static bool Validate<TPermission>(ErpAccessOptions<TPermission> options)
        where TPermission : struct, Enum
        => options.Roles.All(role => !string.IsNullOrWhiteSpace(role.Key) && Enum.IsDefined(role.Value))
            && options.Entries.All(entry => !string.IsNullOrWhiteSpace(entry.Value) && Enum.IsDefined(entry.Key))
            && (options.DeskPermission is not { } desk || Enum.IsDefined(desk))
            && options.CacheLifetime > TimeSpan.Zero;

    private static void ApplyToSignIn<TPermission>(ErpSignInOptions erp, ErpAccessOptions<TPermission> access)
        where TPermission : struct, Enum
    {
        var https = erp.Authority.StartsWith("https://", StringComparison.OrdinalIgnoreCase);

        if (erp.ClientId.Length == 0)
        {
            erp.ClientId = access.ClientId;
        }

        if (access.CookieName.Length > 0)
        {
            erp.CookieName = https && !access.CookieName.StartsWith(HostPrefix, StringComparison.Ordinal)
                ? HostPrefix + access.CookieName
                : access.CookieName;
        }

        if (https)
        {
            erp.SecurePolicy = CookieSecurePolicy.Always;
        }

        if (!erp.BannedMayCall.Contains(HubRoutes.MePattern, StringComparer.OrdinalIgnoreCase))
        {
            erp.BannedMayCall = [.. erp.BannedMayCall, HubRoutes.MePattern];
        }
    }

    private static void AddPolicies<TPermission>(AuthorizationOptions authorization, ErpAccessOptions<TPermission> access)
        where TPermission : struct, Enum
    {
        foreach (var permission in PermissionKeys<TPermission>.All)
        {
            authorization.AddPolicy(
                ErpAccessClaims.PolicyOf(permission),
                policy => policy.RequireAssertion(context => ErpAccessClaims.PermissionsOf<TPermission>(context.User).Contains(permission)));
        }

        if (access.DeskPermission is { } desk)
        {
            authorization.AddPolicy(
                HubEndpoints.OpenPolicyOf(HubApps.Desk),
                policy => policy.RequireAssertion(context => ErpAccessClaims.PermissionsOf<TPermission>(context.User).Contains(desk)));
        }
    }
}
