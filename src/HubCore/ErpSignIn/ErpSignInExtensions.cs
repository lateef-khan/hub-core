using System.Net.Http.Headers;
using System.Security.Claims;
using System.Text;

using HubCore.Builder;
using HubCore.ErpSignIn;
using HubCore.Resilience;

using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authentication.Cookies;
using Microsoft.AspNetCore.Authentication.OpenIdConnect;
using Microsoft.Extensions.DependencyInjection.Extensions;
using Microsoft.Extensions.Options;
using Microsoft.IdentityModel.Protocols.OpenIdConnect;
using Microsoft.IdentityModel.Tokens;

namespace Microsoft.Extensions.DependencyInjection;

/// <summary>Adds the ERP as the Implementation's sign-in.</summary>
public static class ErpSignInExtensions
{
    internal const string Feature = "ErpSignIn";

    /// <summary>
    /// Signs Persons in through an ERP that runs on Frappe: standard OpenID Connect against Frappe's own OAuth server (code
    /// flow with PKCE), then the Hub's own session cookie, an hour long and sliding unless <see cref="ErpSignInOptions.SessionLifetime"/>
    /// says otherwise. The Person id is the ID token's <c>sub</c>, which must be a UUID (the ERP user's <c>frappe</c>
    /// Social Logins row); a token without one fails the sign-in. Reads <see cref="ErpSignInOptions"/> from
    /// <c>Auth:Erp</c>. Makes the ERP's users readable (<see cref="ErpUsers"/>, <see cref="ErpAccessReader"/>, and
    /// <see cref="ErpPersonDirectory"/>, which the host registers with <c>UsePersonDirectory</c>), and
    /// <c>MapHubCore</c> maps <c>/signin</c> and <c>/signout</c>. The host puts <c>UseErpSignInOnApi</c> in its pipeline.
    /// Which roles mean which rights is the company's (ADR 0002); <c>AddErpAccess</c> maps <see cref="ErpAccess.Roles"/> onto its Permissions.
    /// </summary>
    /// <param name="builder">The Hub Core builder.</param>
    /// <param name="configure">Sets or overrides the options in code. A second call adds nothing else, but its <paramref name="configure"/> still applies.</param>
    /// <returns>The same builder.</returns>
    public static IHubCoreBuilder AddErpSignIn(this IHubCoreBuilder builder, Action<ErpSignInOptions>? configure = null)
    {
        ArgumentNullException.ThrowIfNull(builder);

        var first = builder.TryAddFeature(Feature);
        var services = builder.Services;
        var options = services.AddOptions<ErpSignInOptions>();

        if (first)
        {
            options.Bind(builder.Configuration.GetSection(ErpSignInOptions.SectionName));
        }

        // A later call still sets options, so another feature that adds the sign-in for itself cannot swallow the host's.
        if (configure is not null)
        {
            options.Configure(configure);
        }

        if (!first)
        {
            return builder;
        }

        options
            .Validate(o => Uri.TryCreate(o.Authority, UriKind.Absolute, out _), $"{ErpSignInOptions.SectionName}:Authority must be the ERP's origin.")
            .Validate(o => o.ClientId.Length > 0, $"{ErpSignInOptions.SectionName}:ClientId must be set.")
            .Validate(
                o => o.ClientSecret.Length >= ErpSignInOptions.MinimumClientSecretLength,
                $"{ErpSignInOptions.SectionName}:ClientSecret must be at least {ErpSignInOptions.MinimumClientSecretLength} characters.")
            .Validate(o => o.ApiKey.Length > 0 && o.ApiSecret.Length > 0, $"{ErpSignInOptions.SectionName}:ApiKey and ApiSecret must be set.")
            .Validate(o => o.SessionLifetime > TimeSpan.Zero, $"{ErpSignInOptions.SectionName}:SessionLifetime must be more than zero.")
            .ValidateOnStart();

        services.AddHttpClient<ErpUsers>((provider, http) =>
            {
                var o = provider.GetRequiredService<IOptions<ErpSignInOptions>>().Value;
                http.BaseAddress = new Uri((string.IsNullOrEmpty(o.ApiUrl) ? o.Authority : o.ApiUrl).TrimEnd('/') + "/");
                http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue("token", $"{o.ApiKey}:{o.ApiSecret}");
            })
            .AddSafeRetries();
        services.AddScoped<ErpAccessReader>();
        services.AddScoped<ErpPersonDirectory>();

        services.AddAuthentication(auth =>
            {
                auth.DefaultScheme = ErpSignInSchemes.Cookie;
                auth.DefaultChallengeScheme = ErpSignInSchemes.Erp;
            })
            .AddCookie(ErpSignInSchemes.Cookie, _ => { })
            .AddOpenIdConnect(ErpSignInSchemes.Erp, _ => { });

        services.AddOptions<CookieAuthenticationOptions>(ErpSignInSchemes.Cookie)
            .Configure<IOptions<ErpSignInOptions>>((cookie, erp) => ConfigureCookie(cookie, erp.Value));
        services.AddOptions<OpenIdConnectOptions>(ErpSignInSchemes.Erp)
            .Configure<IOptions<ErpSignInOptions>>((oidc, erp) => ConfigureOpenIdConnect(oidc, erp.Value));

        services.AddAuthorization();

        return builder.MapRoutes(MapSignIn);
    }

    private static void ConfigureCookie(CookieAuthenticationOptions cookie, ErpSignInOptions erp)
    {
        cookie.Cookie.Name = erp.CookieName;
        cookie.Cookie.HttpOnly = true;
        // The ERP and the Hub share one site, so Lax carries the cookie into the Hub's frame inside the ERP.
        cookie.Cookie.SameSite = SameSiteMode.Lax;
        cookie.Cookie.SecurePolicy = erp.SecurePolicy;
        cookie.ExpireTimeSpan = erp.SessionLifetime;
        cookie.SlidingExpiration = true;

        // An API call never bounces through a sign-in; the guard decides what a signed-out request gets.
        cookie.Events.OnRedirectToLogin = context =>
        {
            context.Response.StatusCode = StatusCodes.Status401Unauthorized;
            return Task.CompletedTask;
        };
        cookie.Events.OnRedirectToAccessDenied = context =>
        {
            context.Response.StatusCode = StatusCodes.Status403Forbidden;
            return Task.CompletedTask;
        };
    }

    private static void ConfigureOpenIdConnect(OpenIdConnectOptions oidc, ErpSignInOptions erp)
    {
        var authority = erp.Authority.TrimEnd('/');

        oidc.Authority = authority;
        oidc.RequireHttpsMetadata = authority.StartsWith("https://", StringComparison.OrdinalIgnoreCase);
        oidc.ClientId = erp.ClientId;
        oidc.ClientSecret = erp.ClientSecret;
        oidc.CallbackPath = ErpSignInSchemes.CallbackPath;
        oidc.SignInScheme = ErpSignInSchemes.Cookie;
        oidc.ResponseType = OpenIdConnectResponseType.Code;

        // Frappe answers on the query string. And it does not check the client secret when it trades a code for
        // tokens, so PKCE is the lock: a code alone is worth nothing.
        oidc.ResponseMode = OpenIdConnectResponseMode.Query;
        oidc.UsePkce = true;
        oidc.Scope.Clear();
        oidc.Scope.Add("openid");
        oidc.Scope.Add("email");
        oidc.Scope.Add("profile");
        oidc.SaveTokens = false;
        oidc.GetClaimsFromUserInfoEndpoint = false;
        oidc.MapInboundClaims = false;

        // The whole round trip is same-site, and a Lax cookie needs no HTTPS on a local lab.
        oidc.CorrelationCookie.SameSite = SameSiteMode.Lax;
        oidc.CorrelationCookie.SecurePolicy = erp.SecurePolicy;
        oidc.NonceCookie.SameSite = SameSiteMode.Lax;
        oidc.NonceCookie.SecurePolicy = erp.SecurePolicy;

        oidc.TokenValidationParameters = new TokenValidationParameters
        {
            ValidIssuer = authority,
            ValidAudience = erp.ClientId,

            // Frappe signs the ID token HS256 with the client secret and publishes no key set.
            IssuerSigningKey = new SymmetricSecurityKey(Encoding.UTF8.GetBytes(erp.ClientSecret)),
            ValidAlgorithms = [SecurityAlgorithms.HmacSha256],
            NameClaimType = "email",
        };

        oidc.Events.OnTokenValidated = context =>
        {
            var token = context.Principal!;
            var sub = token.FindFirstValue("sub");
            var email = token.FindFirstValue("email");

            if (!Guid.TryParse(sub, out _) || string.IsNullOrEmpty(email))
            {
                context.Fail("The ERP user has no Person id.");
                return Task.CompletedTask;
            }

            // The claims Hub Core reads. Roles are not kept: they are read fresh (see ErpAccessReader).
            context.Principal = new ClaimsPrincipal(new ClaimsIdentity(
                [
                    new Claim(ClaimTypes.NameIdentifier, sub!),
                    new Claim(ClaimTypes.Email, email),
                    new Claim(ClaimTypes.Name, email),
                ],
                ErpSignInSchemes.Erp,
                ClaimTypes.Name,
                ClaimTypes.Role));
            return Task.CompletedTask;
        };
        oidc.Events.OnRemoteFailure = context =>
        {
            context.Response.StatusCode = StatusCodes.Status400BadRequest;
            context.Response.ContentType = "text/plain; charset=utf-8";
            context.HandleResponse();
            return context.Response.WriteAsync("Could not sign you in through the ERP. Reload the page to try again.");
        };
    }

    private static void MapSignIn(IEndpointRouteBuilder endpoints)
    {
        endpoints.MapGet(ErpSignInSchemes.SignInPath, (string? returnUrl, IOptions<ErpSignInOptions> erp) => Results.Challenge(
                new AuthenticationProperties { RedirectUri = IsLocal(returnUrl) ? returnUrl : erp.Value.DefaultReturnPath },
                [ErpSignInSchemes.Erp]))
            .AllowAnonymous()
            .ExcludeFromDescription();

        // ?frame=1 is the ERP's sign-out loading this in a hidden frame: no redirect.
        endpoints.MapGet(ErpSignInSchemes.SignOutPath, async (HttpContext http, IOptions<ErpSignInOptions> erp, string? frame) =>
            {
                await http.SignOutAsync(ErpSignInSchemes.Cookie).ConfigureAwait(false);

                return frame == "1"
                    ? Results.NoContent()
                    : Results.Redirect(erp.Value.Authority.TrimEnd('/') + erp.Value.SignOutReturnPath);
            })
            .AllowAnonymous()
            .ExcludeFromDescription();
    }

    /// <summary>Only a path on this host: <c>/x</c>, never <c>//host</c>, <c>/\host</c>, or a control character.</summary>
    private static bool IsLocal(string? url)
        => !string.IsNullOrEmpty(url) && url[0] == '/' && (url.Length == 1 || (url[1] != '/' && url[1] != '\\'))
            && !url.Any(char.IsControl);
}
