using System.Net;
using System.Net.Http.Json;
using System.Security.Claims;

using HubCore.Launcher;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;
using HubCore.Tests.Threads;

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
    public async Task APersonWithAReadyDeskLinkSeesDeskAndAnUnfinishedCrmLinkShowsNothing()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true), new LinkedUser(Me, HubApps.Crm, "crm-7", Ready: false)]);

        var apps = await world.AppsAsync();

        Assert.Equal(["chat", "desk"], apps.Tiles.Select(tile => tile.Id));
        Assert.Equal(new HubTile("desk", "Desk", "http://desk.example.test/app"), apps.Tiles[1]);
    }

    // With the add-on on, the CRM tile points at the add-on's browser address, not at Hub:CrmUrl.
    [Fact]
    public async Task ATrailingSlashOnTheDeskOrCrmAddressDoesNotDoubleUpInTheTileUrl()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true), new LinkedUser(Me, HubApps.Crm, "crm-7", Ready: true)],
            more: new()
            {
                ["Hub:DeskUrl"] = "http://desk.example.test/",
                ["Hub:CrmUrl"] = "http://other-crm.example.test",
                ["Twenty:PublicUrl"] = "http://crm.example.test/",
            });

        var apps = await world.AppsAsync();

        Assert.Equal("http://desk.example.test/app", apps.Tiles.Single(tile => tile.Id == "desk").Url);
        Assert.Equal(new HubTile("crm", "CRM", "http://crm.example.test/"), apps.Tiles.Single(tile => tile.Id == "crm"));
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
    public async Task TheCrmSignInIsTheAddOnsSignInPageWithANote()
    {
        await using var world = await World.StartAsync(links: [new LinkedUser(Me, HubApps.Crm, "crm-7", Ready: true)]);

        var response = await world.SignInAsync(HubApps.Crm);

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.StartsWith("http://crm.example.test/auth/hub?note=", (await response.Content.ReadFromJsonAsync<SignIn>(Cancel))!.Url, StringComparison.Ordinal);
        Assert.Empty(world.Wire.Requests);
    }

    [Fact]
    public async Task ASignInWithNoReadyLinkIs404AndCallsNoApp()
    {
        await using var world = await World.StartAsync();

        var response = await world.SignInAsync(HubApps.Crm);

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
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
    public async Task ACrmSignInWithAReadyDeskLinkButNoReadyCrmLinkIs404AndCallsNoApp()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true), new LinkedUser(Me, HubApps.Crm, "crm-7", Ready: false)]);

        var response = await world.SignInAsync(HubApps.Crm);

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Empty(world.Wire.Requests);
    }

    // Review Focus 4: no Agent picked, no chat tile; the ready links still show and sign in.
    [Fact]
    public async Task APickerThatPicksNoAgentHidesTheChatButReadyLinksShowAndSignIn()
    {
        await using var world = await World.StartAsync(
            entry: null,
            links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true), new LinkedUser(Me, HubApps.Crm, "crm-7", Ready: true)]);

        Assert.Equal(["desk", "crm"], (await world.AppsAsync()).Tiles.Select(tile => tile.Id));
        Assert.Equal(HttpStatusCode.OK, (await world.SignInAsync(HubApps.Desk)).StatusCode);
    }

    // Review Focus 2: a plain CRM. Its tile opens Hub:CrmUrl in a new tab for every Person, and its sign-in is 404,
    // even for a Person with a ready CRM link.
    [Fact]
    public async Task WithoutTheCrmAddOnTheCrmTileIsANewTabLinkAndItsSignInIs404()
    {
        await using var world = await World.StartAsync(
            links: [new LinkedUser(Me, HubApps.Crm, "crm-7", Ready: true)],
            crmSignIn: false,
            more: new() { ["Hub:CrmUrl"] = "http://crm.example.test/" });

        var apps = await world.AppsAsync();
        var signIn = await world.SignInAsync(HubApps.Crm);

        Assert.Equal(
            [new HubTile("chat", "Chat", "/chat/"), new HubTile("crm", "CRM", "http://crm.example.test/", OpensInNewTab: true)],
            apps.Tiles);
        Assert.Equal(HttpStatusCode.NotFound, signIn.StatusCode);
    }

    [Fact]
    public async Task TheImplementationsOwnTilesComeAfterHubCoresTiles()
    {
        await using var world = await World.StartAsync(links: [new LinkedUser(Me, HubApps.Desk, "7", Ready: true)], ownTiles: true);

        var apps = await world.AppsAsync();

        Assert.Equal(["chat", "desk", "settings"], apps.Tiles.Select(tile => tile.Id));
        Assert.Equal(SettingsTiles.Settings, apps.Tiles[2]);
    }

    // Review Focus 3.
    [Theory]
    [InlineData("visitor:a-visitor-key")]
    [InlineData(null)]
    public async Task AVisitorOrNobodyIsRefusedOnBothRoutes(string? who)
    {
        await using var world = await World.StartAsync(
            caller: who, links: [new LinkedUser("a-visitor-key", HubApps.Desk, "7", Ready: true)]);

        var apps = await world.Client.GetAsync($"{HubEndpointsPattern}/apps", Cancel);
        var signIn = await world.Client.PostAsync($"{HubEndpointsPattern}/desk/sign-in", content: null, Cancel);

        Assert.Equal((HttpStatusCode.Unauthorized, HttpStatusCode.Unauthorized), (apps.StatusCode, signIn.StatusCode));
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

    private sealed class World(IHost host, ReplayingHandler wire, HttpClient client) : IAsyncDisposable
    {
        public ReplayingHandler Wire { get; } = wire;

        public HttpClient Client { get; } = client;

        public static async Task<World> StartAsync(
            string? caller = "person:" + Me,
            string? entry = "main",
            LinkedUser[]? links = null,
            bool crmSignIn = true,
            bool ownTiles = false,
            Dictionary<string, string?>? more = null)
        {
            var wire = Replay("sso_link");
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

                    if (crmSignIn)
                    {
                        hub.AddCrmSignIn();
                    }

                    if (ownTiles)
                    {
                        hub.UseLauncherTiles<SettingsTiles>();
                    }

                    services.AddSingleton<ILinkedUserStore>(store);
                    services.AddSingleton<IPersonDirectory>(new FakePersonDirectory());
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

            return new World(host, wire, client);
        }

        public async Task<AppList> AppsAsync()
        {
            var response = await Client.GetAsync($"{HubEndpointsPattern}/apps", Cancel);
            Assert.Equal(HttpStatusCode.OK, response.StatusCode);
            return (await response.Content.ReadFromJsonAsync<AppList>(Cancel))!;
        }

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
