using System.Text;

using Microsoft.AspNetCore.Authorization;
using Microsoft.Extensions.Options;

namespace HubCore.Launcher;

/// <summary>The Launcher's routes: which tiles a Person sees, and the one-time link that opens each app.</summary>
internal static class HubEndpoints
{
    /// <summary>The route prefix the Launcher answers on.</summary>
    public const string Pattern = "/v1/hub";

    /// <summary>Maps the Launcher's routes on <see cref="Pattern"/>.</summary>
    /// <param name="endpoints">The route builder of the host.</param>
    /// <returns>The same builder.</returns>
    public static IEndpointRouteBuilder MapLauncher(this IEndpointRouteBuilder endpoints)
    {
        ArgumentNullException.ThrowIfNull(endpoints);

        endpoints.MapGet($"{Pattern}/apps", ListAsync)
            .Describe("listHubApps")
            .Produces<HubAppList>();

        endpoints.MapPost($"{Pattern}/{{app}}/sign-in", SignInAsync)
            .Describe("openHubApp")
            .Produces<HubSignIn>()
            .Produces(StatusCodes.Status404NotFound);

        endpoints.MapGet($"{Pattern}/{{app}}/open", OpenAsync)
            .Describe("goToHubApp")
            .Produces(StatusCodes.Status302Found)
            .Produces(StatusCodes.Status403Forbidden)
            .Produces(StatusCodes.Status404NotFound)
            .Produces(StatusCodes.Status429TooManyRequests, contentType: "text/html");

        return endpoints;
    }

    /// <summary>
    /// The policy the Implementation may register to say who may open <paramref name="app"/> with
    /// <see cref="OpenAsync"/>. With no such policy, any Person may.
    /// </summary>
    /// <param name="app">The app's id, such as <c>desk</c>.</param>
    /// <returns>The policy's name.</returns>
    public static string OpenPolicyOf(string app) => $"hub:open:{app}";

    /// <summary>Names one route in the OpenAPI document, and declares the 401 every route here can answer.</summary>
    private static RouteHandlerBuilder Describe(this RouteHandlerBuilder route, string operationId)
        => route
            .WithName(operationId)
            .WithTags("Hub")
            .Produces(StatusCodes.Status401Unauthorized);

    /// <summary>
    /// The Person's tiles: the chat when the entry Agent picker picks an Agent for them; the Desk, then each Linked app
    /// in the order the Implementation added them, each from a ready Linked user alone; then the Implementation's own.
    /// </summary>
    private static async Task<IResult> ListAsync(
        HttpContext http,
        ICallerReader callers,
        IEntryAgentPicker picker,
        ILinkedUserStore links,
        IEnumerable<ILinkedApp> linkedApps,
        IOptions<HubOptions> options,
        CancellationToken cancellationToken)
    {
        if (PersonOf(http, callers) is not { } person)
        {
            return TypedResults.Unauthorized();
        }

        var hub = options.Value;
        List<HubTile> tiles = [];

        if (await picker.PickAsync(http.User, cancellationToken).ConfigureAwait(false) is not null)
        {
            tiles.Add(new HubTile("chat", hub.ChatTitle, hub.ChatPath));
        }

        var ready = (await links.ListAsync(person.Id, cancellationToken).ConfigureAwait(false))
            .Where(link => link.Ready)
            .Select(link => link.App)
            .ToHashSet(StringComparer.Ordinal);

        if (ready.Contains(HubApps.Desk))
        {
            tiles.Add(new HubTile(HubApps.Desk, "Desk", $"{hub.DeskUrl.TrimEnd('/')}/app"));
        }

        tiles.AddRange(linkedApps
            .Where(app => ready.Contains(app.App) && !string.IsNullOrWhiteSpace(app.TileUrl))
            .Select(app => new HubTile(app.App, app.Name, app.TileUrl)));

        if (http.RequestServices.GetService<ILauncherTiles>() is { } own)
        {
            tiles.AddRange(await own.ListAsync(http.User, cancellationToken).ConfigureAwait(false));
        }

        return TypedResults.Ok(new HubAppList(tiles));
    }

    /// <summary>A one-time link into <paramref name="app"/>, for the caller's own ready Linked user there.</summary>
    private static async Task<IResult> SignInAsync(
        HttpContext http,
        ICallerReader callers,
        ILinkedUserStore links,
        DeskAppSignIn desk,
        IEnumerable<ILinkedApp> linkedApps,
        string app,
        CancellationToken cancellationToken)
    {
        if (PersonOf(http, callers) is not { } person)
        {
            return TypedResults.Unauthorized();
        }

        Func<LinkedUser, CancellationToken, Task<Uri?>>? signIn = app == HubApps.Desk
            ? desk.SignInUrlAsync
            : linkedApps.FirstOrDefault(linked => linked.App == app) is { } linkedApp ? linkedApp.SignInUrlAsync : null;

        if (signIn is null
            || await links.GetAsync(person.Id, app, cancellationToken).ConfigureAwait(false) is not { Ready: true } link
            || await signIn(link, cancellationToken).ConfigureAwait(false) is not { } url)
        {
            return TypedResults.NotFound();
        }

        return TypedResults.Ok(new HubSignIn(url.OriginalString));
    }

    /// <summary>
    /// A browser visit, such as a frame's source, that ends signed in to <paramref name="app"/>: it makes the Person's
    /// user there on the first visit, then redirects to a one-time sign-in link. A frame with no parent of its own can
    /// open an app this way, and an app's own login page can send a signed-out visitor here to come back signed in.
    /// A Person who opens the same app a fourth time inside a minute gets a plain page and a 429, so a failing link
    /// cannot loop.
    /// </summary>
    private static async Task<IResult> OpenAsync(
        HttpContext http,
        ICallerReader callers,
        ILinkedUserStore links,
        LinkPerson linking,
        DeskAppSignIn desk,
        OpenGuard guard,
        IEnumerable<ILinkedApp> linkedApps,
        string app,
        CancellationToken cancellationToken)
    {
        if (PersonOf(http, callers) is not { } person)
        {
            return TypedResults.Unauthorized();
        }

        if (http.RequestServices.GetService<IAuthorizationPolicyProvider>() is { } policies
            && await policies.GetPolicyAsync(OpenPolicyOf(app)).ConfigureAwait(false) is { } policy
            && !(await http.RequestServices.GetRequiredService<IAuthorizationService>().AuthorizeAsync(http.User, policy).ConfigureAwait(false)).Succeeded)
        {
            return TypedResults.Forbid();
        }

        Func<LinkedUser, CancellationToken, Task<Uri?>>? signIn = app == HubApps.Desk
            ? desk.SignInUrlAsync
            : linkedApps.FirstOrDefault(linked => linked.App == app) is { } linkedApp ? linkedApp.SignInUrlAsync : null;

        if (signIn is null)
        {
            return TypedResults.NotFound();
        }

        if (!await guard.TryOpenAsync(person.Id, app, cancellationToken).ConfigureAwait(false))
        {
            return TooManyOpens(http, app);
        }

        if (await links.GetAsync(person.Id, app, cancellationToken).ConfigureAwait(false) is not { Ready: true })
        {
            await linking.RunAsync(person.Id, app, cancellationToken).ConfigureAwait(false);
        }

        if (await links.GetAsync(person.Id, app, cancellationToken).ConfigureAwait(false) is not { Ready: true } link
            || await signIn(link, cancellationToken).ConfigureAwait(false) is not { } url)
        {
            return TypedResults.NotFound();
        }

        http.Response.Headers.CacheControl = "no-store";
        return TypedResults.Redirect(url.OriginalString);
    }

    private static IResult TooManyOpens(HttpContext http, string app)
    {
        var name = app == HubApps.Desk ? "the Desk" : System.Net.WebUtility.HtmlEncode(app);

        http.Response.Headers.CacheControl = "no-store";
        http.Response.Headers.RetryAfter = ((int)OpenGuard.Window.TotalSeconds).ToString(System.Globalization.CultureInfo.InvariantCulture);

        return Results.Text(
            $"<!doctype html><meta charset=\"utf-8\"><title>Could not sign in</title><p>Could not sign in to {name}. Reload in a minute.</p>",
            "text/html",
            Encoding.UTF8,
            StatusCodes.Status429TooManyRequests);
    }

    /// <summary>The signed-in Person behind the request; a Visitor or nobody is not one.</summary>
    private static Caller? PersonOf(HttpContext http, ICallerReader callers)
        => callers.Read(http.User) is { Kind: CallerKind.Person } caller ? caller : null;
}
