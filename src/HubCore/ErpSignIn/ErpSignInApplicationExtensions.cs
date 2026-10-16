using System.Security.Claims;

using HubCore.ErpSignIn;

using Microsoft.AspNetCore.Authentication;
using Microsoft.AspNetCore.Authorization;
using Microsoft.Extensions.Options;

namespace Microsoft.AspNetCore.Builder;

/// <summary>Puts the ERP sign-in in front of the API.</summary>
public static class ErpSignInApplicationExtensions
{
    /// <summary>
    /// Locks the API, and calls <c>UseAuthentication</c> itself. A signed-out browser visit (a page or a frame) is sent
    /// through the ERP and back; a signed-out fetch gets 401. A write from another origin is refused with 403, because the
    /// session cookie rides on any same-site request. A banned Person gets 401 everywhere but
    /// <see cref="ErpSignInOptions.BannedMayCall"/>. Only <see cref="ErpSignInOptions.ProtectedPathPrefixes"/> are locked,
    /// less <see cref="ErpSignInOptions.OpenPathPrefixes"/>, endpoints that are <c>AllowAnonymous</c>, and endpoints that name an
    /// authentication scheme of their own.
    /// </summary>
    /// <param name="app">The host's pipeline.</param>
    /// <param name="isBanned">
    /// Says whether the signed-in Person is banned, from the claims the host added with its own claims transformation
    /// (from <see cref="ErpAccessReader"/>). With none, nobody is.
    /// </param>
    /// <returns>The same pipeline.</returns>
    public static IApplicationBuilder UseErpSignInOnApi(this IApplicationBuilder app, Func<ClaimsPrincipal, bool>? isBanned = null)
    {
        ArgumentNullException.ThrowIfNull(app);

        var options = app.ApplicationServices.GetRequiredService<IOptions<ErpSignInOptions>>().Value;

        app.UseAuthentication();

        return app.Use(async (context, next) =>
        {
            var request = context.Request;

            if (!IsGuarded(request.Path, options) || IsOpen(context.GetEndpoint()))
            {
                await next().ConfigureAwait(false);
                return;
            }

            if (context.User.Identity?.IsAuthenticated != true)
            {
                if (HttpMethods.IsGet(request.Method) && request.Headers["Sec-Fetch-Mode"] == "navigate")
                {
                    var back = new AuthenticationProperties { RedirectUri = request.PathBase + request.Path + request.QueryString };
                    await context.ChallengeAsync(ErpSignInSchemes.Erp, back).ConfigureAwait(false);
                    return;
                }

                context.Response.StatusCode = StatusCodes.Status401Unauthorized;
                return;
            }

            if (!HttpMethods.IsGet(request.Method) && !HttpMethods.IsHead(request.Method) && !HttpMethods.IsOptions(request.Method)
                && request.Headers["Sec-Fetch-Site"] != "same-origin")
            {
                context.Response.StatusCode = StatusCodes.Status403Forbidden;
                return;
            }

            if (isBanned?.Invoke(context.User) == true && !Matches(request.Path, options.BannedMayCall))
            {
                context.Response.StatusCode = StatusCodes.Status401Unauthorized;
                return;
            }

            await next().ConfigureAwait(false);
        });
    }

    private static bool IsOpen(Endpoint? endpoint)
        => endpoint?.Metadata.GetMetadata<IAllowAnonymous>() is not null
            || endpoint?.Metadata.GetOrderedMetadata<IAuthorizeData>().Any(data => !string.IsNullOrWhiteSpace(data.AuthenticationSchemes)) == true;

    private static bool IsGuarded(PathString path, ErpSignInOptions options)
        => !Matches(path, options.OpenPathPrefixes) && Matches(path, options.ProtectedPathPrefixes);

    private static bool Matches(PathString path, string[] prefixes)
        => prefixes.Any(prefix => path.StartsWithSegments(prefix, StringComparison.OrdinalIgnoreCase));
}
