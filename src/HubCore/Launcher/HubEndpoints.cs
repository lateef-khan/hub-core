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

        return endpoints;
    }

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
            .Where(app => app.App != HubApps.Desk && ready.Contains(app.App) && !string.IsNullOrWhiteSpace(app.TileUrl))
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

    /// <summary>The signed-in Person behind the request; a Visitor or nobody is not one.</summary>
    private static Caller? PersonOf(HttpContext http, ICallerReader callers)
        => callers.Read(http.User) is { Kind: CallerKind.Person } caller ? caller : null;
}
