using System.Buffers.Text;
using System.Net;
using System.Net.Http.Json;
using System.Security.Claims;
using System.Text.Json;

using HubCore.Launcher;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;
using HubCore.Tests.Threads;

using Microsoft.AspNetCore.Authorization;
using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

using static HubCore.Tests.Launcher.TestLauncher;

namespace HubCore.Tests.Launcher;

/// <summary>The Launcher's tiles and sign-in routes, behind the fake sign-in, with the routes <c>MapHubCore</c> maps.</summary>
public sealed class HubEndpointsTests
{
    private const string Me = "person-1";

    [Fact]
    public async Task APersonWithNoLinksSeesOnlyTheChatAsTheOptionsNameIt()
    {
        await using var world = await World.StartAsync(more: new() { ["Hub:ChatTitle"] = "Hub AI", ["Hub:ChatPath"] = "/staff/" });

        var apps = await world.AppsAsync();

        Assert.Equal([new HubTile("chat", "Hub AI", "/staff/")], apps.Tiles);
    }

    [Fact]
    public async Task AReadyDeskLinkShowsTheDeskAndAnUnfinishedLinkedAppLinkShowsNothing()
    {
        var erp = new FakeLinkedApp("erp", "ERP");
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true), new LinkedUser(Me, "erp", "erp-7", Ready: false)],
            linkedApps: [erp]);

        var apps = await world.AppsAsync();

        Assert.Equal([new HubTile("chat", "Chat", "/chat/"), new HubTile("desk", "Desk", "http://desk.example.test/app")], apps.Tiles);
    }

    [Fact]
    public async Task ATrailingSlashOnTheDeskAddressDoesNotDoubleUpInTheTileUrl()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true)],
            more: new() { ["Hub:DeskUrl"] = "http://desk.example.test/" });

        var apps = await world.AppsAsync();

        Assert.Equal("http://desk.example.test/app", apps.Tiles.Single(tile => tile.Id == "desk").Url);
    }

    [Fact]
    public async Task LinkedAppsComeAfterTheDeskInTheOrderTheyWereAddedThenTheImplementationsOwnTiles()
    {
        await using var world = await World.StartAsync(
            links:
            [
                new LinkedUser(Me, "files", "f-7", Ready: true),
                new LinkedUser(Me, "erp", "erp-7", Ready: true),
                new LinkedUser(Me, HubApps.Desk, "7", Ready: true),
            ],
            linkedApps: [new FakeLinkedApp("erp", "ERP"), new FakeLinkedApp("files", "Files", "https://files.example.test/")],
            ownTiles: true);

        var apps = await world.AppsAsync();

        Assert.Equal(
            [
                new HubTile("chat", "Chat", "/chat/"),
                new HubTile("desk", "Desk", "http://desk.example.test/app"),
                new HubTile("erp", "ERP", "https://erp.example.test/app"),
                new HubTile("files", "Files", "https://files.example.test/"),
                SettingsTiles.Settings,
            ],
            apps.Tiles);
    }

    [Fact]
    public async Task ALinkedAppWithNoTileUrlDrawsNoTileButStillSignsIn()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, "erp", "erp-7", Ready: true)],
            linkedApps: [new FakeLinkedApp("erp", "ERP", tileUrl: string.Empty)]);

        Assert.Equal(["chat"], (await world.AppsAsync()).Tiles.Select(tile => tile.Id));
        Assert.Equal(HttpStatusCode.OK, (await world.SignInAsync("erp")).StatusCode);
    }

    [Fact]
    public async Task AHostWithNoLinkedAppsListsTheChatTheDeskAndItsOwnTiles()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true), new LinkedUser(Me, "crm", "crm-7", Ready: true)],
            ownTiles: true);

        var apps = await world.AppsAsync();

        Assert.Equal(["chat", "desk", "settings"], apps.Tiles.Select(tile => tile.Id));
        Assert.Equal(HttpStatusCode.NotFound, (await world.SignInAsync("crm")).StatusCode);
    }

    [Fact]
    public async Task TheDeskSignInReturnsChatwootsLinkForTheCallersOwnUser()
    {
        await using var world = await World.StartAsync(links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true)]);

        var response = await world.SignInAsync(HubApps.Desk);

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal(
            "http://desk.example.test:53000/app/login?email=lateef.khan%40example.test&sso_auth_token=REDACTED",
            (await response.Content.ReadFromJsonAsync<SignIn>(Cancel))!.Url);
        var request = Assert.Single(world.Wire.Requests);
        Assert.Equal(($"{Platform}/users/7/login", PlatformToken), (request.Url, request.Token));
    }

    [Fact]
    public async Task ALinkedAppSignInIsTheAppsLinkForTheCallersOwnUser()
    {
        var erp = new FakeLinkedApp("erp", "ERP");
        await using var world = await World.StartAsync(links: [new LinkedUser(Me, "erp", "erp-7", Ready: true)], linkedApps: [erp]);

        var response = await world.SignInAsync("erp");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal("https://erp.example.test/sign-in?user=erp-7", (await response.Content.ReadFromJsonAsync<SignIn>(Cancel))!.Url);
        Assert.Equal(["sign-in:erp-7"], erp.Calls);
        Assert.Empty(world.Wire.Requests);
    }

    // The Twenty plug is the CRM: its tile is the add-on's browser address, and its sign-in the add-on's page with a note.
    [Fact]
    public async Task TheTwentyAppIsTheCrmTileAndSignsInThroughTheAddOnsNote()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, "crm", "crm-7", Ready: true)],
            twenty: true,
            more: new() { ["Twenty:PublicUrl"] = "http://crm.example.test/" });

        var apps = await world.AppsAsync();
        var response = await world.SignInAsync("crm");

        Assert.Equal(new HubTile("crm", "CRM", "http://crm.example.test/"), apps.Tiles.Single(tile => tile.Id == "crm"));
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.StartsWith("http://crm.example.test/auth/hub?note=", (await response.Content.ReadFromJsonAsync<SignIn>(Cancel))!.Url, StringComparison.Ordinal);
        Assert.Empty(world.Wire.Requests);
    }

    [Fact]
    public async Task TheFrappeAppIsTheErpTileAndSignsInThroughTheFrappeMethod()
    {
        await using var world = await World.StartAsync(links: [new LinkedUser(Me, "erp", "jw.hackett@example.test", Ready: true)], erp: true);

        var apps = await world.AppsAsync();
        var response = await world.SignInAsync("erp");

        Assert.Equal(new HubTile("erp", "ERP", "http://erp.example.test/desk"), apps.Tiles.Single(tile => tile.Id == "erp"));
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.StartsWith(
            "http://erp.example.test/api/method/hub_sign_in.sign_in?note=",
            (await response.Content.ReadFromJsonAsync<SignIn>(Cancel))!.Url,
            StringComparison.Ordinal);
        Assert.Empty(world.Wire.Requests);
    }

    [Fact]
    public async Task TwoFrappeAppsOnOneSiteAreTwoTilesInOrderAndEachNoteNamesItsApp()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, "erp", "jw.hackett@example.test", Ready: true), new LinkedUser(Me, "crm", "jw.hackett@example.test", Ready: true)],
            erp: true,
            crm: true);

        var apps = await world.AppsAsync();

        Assert.Equal(
            [new HubTile("erp", "ERP", "http://erp.example.test/desk"), new HubTile("crm", "CRM", "http://erp.example.test/crm")],
            apps.Tiles.Where(tile => tile.Id is "erp" or "crm"));
        Assert.Equal("erp", await NoteAudienceAsync(world, "erp"));
        Assert.Equal("crm", await NoteAudienceAsync(world, "crm"));
        Assert.Empty(world.Wire.Requests);
    }

    [Fact]
    public async Task AddingTheSameFrappeAppTwiceDrawsOneTile()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, "erp", "jw.hackett@example.test", Ready: true)],
            erp: true,
            plugs: hub => hub.AddFrappeApp("erp", "ERP", "/desk"));

        Assert.Equal(["erp"], (await world.AppsAsync()).Tiles.Where(tile => tile.Id == "erp").Select(tile => tile.Id));
    }

    private static async Task<string?> NoteAudienceAsync(World world, string app)
    {
        var response = await world.SignInAsync(app);
        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        var url = new Uri((await response.Content.ReadFromJsonAsync<SignIn>(Cancel))!.Url);
        var note = Uri.UnescapeDataString(url.Query.TrimStart('?')["note=".Length..]);

        return JsonDocument.Parse(Base64Url.DecodeFromChars(note.Split('.')[1])).RootElement.GetProperty("aud").GetString();
    }

    [Fact]
    public async Task ASignInWithNoReadyLinkIs404AndCallsNoApp()
    {
        var erp = new FakeLinkedApp("erp", "ERP");
        await using var world = await World.StartAsync(linkedApps: [erp]);

        var response = await world.SignInAsync("erp");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Empty(erp.Calls);
        Assert.Empty(world.Wire.Requests);
    }

    [Fact]
    public async Task ADeskLinkBelongingToAnotherPersonIs404AndCallsNoApp()
    {
        await using var world = await World.StartAsync(links: [new LinkedUser("person-2", HubApps.Desk, "7", Ready: true)]);

        var response = await world.SignInAsync(HubApps.Desk);

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Empty(world.Wire.Requests);
    }

    [Fact]
    public async Task AnUnknownAppIs404()
    {
        await using var world = await World.StartAsync(links: [new LinkedUser(Me, "mail", "7", Ready: true)]);

        var response = await world.SignInAsync("mail");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task ALinkedAppSignInWithAReadyDeskLinkButNoReadyLinkThereIs404AndCallsNoApp()
    {
        var erp = new FakeLinkedApp("erp", "ERP");
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true), new LinkedUser(Me, "erp", "erp-7", Ready: false)],
            linkedApps: [erp]);

        var response = await world.SignInAsync("erp");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Empty(erp.Calls);
        Assert.Empty(world.Wire.Requests);
    }

    // No Agent picked, no chat tile; the ready links still show and sign in.
    [Fact]
    public async Task APickerThatPicksNoAgentHidesTheChatButReadyLinksShowAndSignIn()
    {
        await using var world = await World.StartAsync(
            entry: null,
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true), new LinkedUser(Me, "erp", "erp-7", Ready: true)],
            linkedApps: [new FakeLinkedApp("erp", "ERP")]);

        Assert.Equal(["desk", "erp"], (await world.AppsAsync()).Tiles.Select(tile => tile.Id));
        Assert.Equal(HttpStatusCode.OK, (await world.SignInAsync(HubApps.Desk)).StatusCode);
    }

    [Fact]
    public async Task OpeningTheDeskWithAReadyLinkRedirectsToChatwootsLinkAndIsNeverCached()
    {
        await using var world = await World.StartAsync(links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true)]);

        var response = await world.OpenAsync(HubApps.Desk);

        Assert.Equal(HttpStatusCode.Redirect, response.StatusCode);
        Assert.Equal(
            "http://desk.example.test:53000/app/login?email=lateef.khan%40example.test&sso_auth_token=REDACTED",
            response.Headers.Location!.OriginalString);
        Assert.Equal("no-store", response.Headers.CacheControl!.ToString());
        Assert.Equal([$"{Platform}/users/7/login"], world.Wire.Requests.Select(request => request.Url));
    }

    [Fact]
    public async Task OpeningTheDeskForTheFirstTimeMakesTheUserThenRedirects()
    {
        await using var world = await World.StartAsync(
            payloads:
            [
                "platform_user_created",
                "agents",
                "account_user_created",
                "inbox_members",
                "inbox_members",
                "user_token",
                "profile_new_user",
                "notification_settings_default",
                "notification_settings_updated",
                "profile_new_user",
                "sso_link",
            ],
            persons: [new PersonCard(Me, "Lateef Khan", "lateef.khan@example.test")]);

        var response = await world.OpenAsync(HubApps.Desk);

        Assert.Equal(HttpStatusCode.Redirect, response.StatusCode);
        Assert.Equal("no-store", response.Headers.CacheControl!.ToString());
        Assert.StartsWith("http://desk.example.test:53000/app/login?", response.Headers.Location!.OriginalString, StringComparison.Ordinal);
        Assert.Equal($"{Platform}/users", world.Wire.Requests[0].Url);
        Assert.Equal($"{Platform}/users/4/login", world.Wire.Requests[^1].Url);
    }

    [Fact]
    public async Task OpeningALinkedAppRedirectsToTheAppsLinkForTheCallersOwnUser()
    {
        var erp = new FakeLinkedApp("erp", "ERP");
        await using var world = await World.StartAsync(links: [new LinkedUser(Me, "erp", "erp-7", Ready: true)], linkedApps: [erp]);

        var response = await world.OpenAsync("erp");

        Assert.Equal(HttpStatusCode.Redirect, response.StatusCode);
        Assert.Equal("https://erp.example.test/sign-in?user=erp-7", response.Headers.Location!.OriginalString);
        Assert.Equal(["sign-in:erp-7"], erp.Calls);
    }

    [Fact]
    public async Task OpeningAnUnknownAppIs404()
    {
        await using var world = await World.StartAsync();

        Assert.Equal(HttpStatusCode.NotFound, (await world.OpenAsync("mail")).StatusCode);
        Assert.Empty(world.Wire.Requests);
    }

    [Fact]
    public async Task APolicyForTheAppThatRefusesTheCallerIs403AndCallsNoApp()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true)],
            authorization: options => options.AddPolicy(HubEndpoints.OpenPolicyOf(HubApps.Desk), policy => policy.RequireAssertion(_ => false)));

        var response = await world.OpenAsync(HubApps.Desk);

        Assert.Equal(HttpStatusCode.Forbidden, response.StatusCode);
        Assert.Empty(world.Wire.Requests);
    }

    [Fact]
    public async Task APolicyForTheAppThatPassesTheCallerLetsTheOpenThrough()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true)],
            authorization: options => options.AddPolicy(HubEndpoints.OpenPolicyOf(HubApps.Desk), policy => policy.RequireAuthenticatedUser()));

        Assert.Equal(HttpStatusCode.Redirect, (await world.OpenAsync(HubApps.Desk)).StatusCode);
    }

    // Chatwoot allows 5 one-time links per 5 minutes; a login page that bounces here must not spend them all.
    [Fact]
    public async Task AFourthOpenOfOneAppByOnePersonInAMinuteIs429WithAPlainPageAndNoLink()
    {
        await using var world = await World.StartAsync(links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true)]);

        for (var open = 1; open <= 3; open++)
        {
            Assert.Equal(HttpStatusCode.Redirect, (await world.OpenAsync(HubApps.Desk)).StatusCode);
        }

        var fourth = await world.OpenAsync(HubApps.Desk);

        Assert.Equal(HttpStatusCode.TooManyRequests, fourth.StatusCode);
        Assert.Equal("text/html", fourth.Content.Headers.ContentType!.MediaType);
        Assert.Contains("Could not sign in to the Desk. Reload in a minute.", await fourth.Content.ReadAsStringAsync(Cancel), StringComparison.Ordinal);
        Assert.Equal("no-store", fourth.Headers.CacheControl!.ToString());
        Assert.Equal(3, world.Wire.Requests.Count);
    }

    [Fact]
    public async Task TheCountOfOpensIsPerPersonPerAppAndEndsAfterAMinute()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true), new LinkedUser(Me, "erp", "erp-7", Ready: true)],
            linkedApps: [new FakeLinkedApp("erp", "ERP")]);

        for (var open = 1; open <= 3; open++)
        {
            await world.OpenAsync(HubApps.Desk);
        }

        Assert.Equal(HttpStatusCode.TooManyRequests, (await world.OpenAsync(HubApps.Desk)).StatusCode);
        Assert.Equal(HttpStatusCode.Redirect, (await world.OpenAsync("erp")).StatusCode);

        world.Clock.Now += TimeSpan.FromSeconds(61);

        Assert.Equal(HttpStatusCode.Redirect, (await world.OpenAsync(HubApps.Desk)).StatusCode);
    }

    [Theory]
    [InlineData("visitor:a-visitor-key")]
    [InlineData(null)]
    public async Task AVisitorOrNobodyIsRefusedOnEveryRoute(string? who)
    {
        await using var world = await World.StartAsync(
            caller: who, links: [new LinkedUser("a-visitor-key", HubApps.Desk, "7", Ready: true)]);

        var apps = await world.Client.GetAsync($"{HubEndpointsPattern}/apps", Cancel);
        var signIn = await world.Client.PostAsync($"{HubEndpointsPattern}/desk/sign-in", content: null, Cancel);
        var open = await world.OpenAsync(HubApps.Desk);

        Assert.Equal(
            (HttpStatusCode.Unauthorized, HttpStatusCode.Unauthorized, HttpStatusCode.Unauthorized),
            (apps.StatusCode, signIn.StatusCode, open.StatusCode));
        Assert.Empty(world.Wire.Requests);
    }

    private const string HubEndpointsPattern = "/v1/hub";

    private sealed record AppList(IReadOnlyList<HubTile> Tiles);

    private sealed record SignIn(string Url);

    private sealed class SettingsTiles : ILauncherTiles
    {
        public static readonly HubTile Settings = new("settings", "Settings", "/chat/settings.html");

        public ValueTask<IReadOnlyList<HubTile>> ListAsync(ClaimsPrincipal principal, CancellationToken cancellationToken)
            => ValueTask.FromResult<IReadOnlyList<HubTile>>([Settings]);
    }

    private sealed class World(IHost host, ReplayingHandler wire, HttpClient client, TestTimeProvider clock) : IAsyncDisposable
    {
        public ReplayingHandler Wire { get; } = wire;

        public TestTimeProvider Clock { get; } = clock;

        public HttpClient Client { get; } = client;

        public static async Task<World> StartAsync(
            string? caller = "person:" + Me,
            string? entry = "main",
            LinkedUser[]? links = null,
            FakeLinkedApp[]? linkedApps = null,
            bool twenty = false,
            bool erp = false,
            bool crm = false,
            bool ownTiles = false,
            Dictionary<string, string?>? more = null,
            Action<HubCore.Builder.IHubCoreBuilder>? plugs = null,
            string[]? payloads = null,
            PersonCard[]? persons = null,
            Action<AuthorizationOptions>? authorization = null)
        {
            var wire = Replay(payloads ?? ["sso_link"]);
            var clock = new TestTimeProvider(new DateTimeOffset(2026, 10, 16, 9, 0, 0, TimeSpan.Zero));
            var store = new InMemoryLinkedUserStore();

            foreach (var link in links ?? [])
            {
                await store.SaveAsync(link, Cancel);
            }

            var configuration = new ConfigurationBuilder().AddInMemoryCollection(Settings(more)).Build();

            var host = await ThreadTestHost.StartAsync(
                services =>
                {
                    var hub = services.AddHubCore(configuration).AddLauncher();

                    foreach (var linkedApp in linkedApps ?? [])
                    {
                        services.AddSingleton<ILinkedApp>(linkedApp);
                    }

                    if (twenty)
                    {
                        hub.AddTwentyApp();
                    }

                    if (erp)
                    {
                        hub.AddFrappeApp("erp", "ERP", "/desk");
                    }

                    if (crm)
                    {
                        hub.AddFrappeApp("crm", "CRM", "/crm");
                    }

                    plugs?.Invoke(hub);

                    if (ownTiles)
                    {
                        hub.UseLauncherTiles<SettingsTiles>();
                    }

                    // The startup pass over the Desk users has tests of its own; here the wire shows only the sign-in's calls.
                    services.Remove(services.Single(descriptor => descriptor.ImplementationType == typeof(HubCore.Desk.DeskAlertsBackfill)));

                    services.AddSingleton<ILinkedUserStore>(store);
                    services.AddSingleton<IPersonDirectory>(new FakePersonDirectory(persons ?? []));
                    services.AddSingleton<TimeProvider>(clock);

                    if (authorization is not null)
                    {
                        services.AddAuthorization(authorization);
                    }

                    services.AddSingleton<IEntryAgentPicker>(new FakeEntryAgentPicker(entry));
                    services.ConfigureHttpClientDefaults(client => client.ConfigurePrimaryHttpMessageHandler(() => wire));
                },
                app =>
                {
                    app.UseAuthentication();
                    app.UseRouting();
                    app.UseEndpoints(endpoints => endpoints.MapHubCore());
                });

            var client = host.GetTestClient();

            if (caller is not null)
            {
                client.DefaultRequestHeaders.Add(ThreadTestHost.CallerHeader, caller);
            }

            return new World(host, wire, client, clock);
        }

        public async Task<AppList> AppsAsync()
        {
            var response = await Client.GetAsync($"{HubEndpointsPattern}/apps", Cancel);
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);
            return (await response.Content.ReadFromJsonAsync<AppList>(Cancel))!;
        }

        public Task<HttpResponseMessage> OpenAsync(string app)
            => Client.GetAsync($"{HubEndpointsPattern}/{app}/open", Cancel);

        public Task<HttpResponseMessage> SignInAsync(string app)
            => Client.PostAsync($"{HubEndpointsPattern}/{app}/sign-in", content: null, Cancel);

        public async ValueTask DisposeAsync()
        {
            Client.Dispose();
            await host.StopAsync(Cancel);
            host.Dispose();
        }
    }
}
