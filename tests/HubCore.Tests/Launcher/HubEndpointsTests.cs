using System.Net;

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

/// <summary>The route that opens an app signed in, behind the fake sign-in, with the routes <c>MapHubCore</c> maps.</summary>
public sealed class HubEndpointsTests
{
    private const string Me = "person-1";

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
    public async Task AVisitorOrNobodyIsRefusedOnTheOpenRoute(string? who)
    {
        await using var world = await World.StartAsync(
            caller: who, links: [new LinkedUser("a-visitor-key", HubApps.Desk, "7", Ready: true)]);

        var open = await world.OpenAsync(HubApps.Desk);

        Assert.Equal(HttpStatusCode.Unauthorized, open.StatusCode);
        Assert.Empty(world.Wire.Requests);
    }

    private const string HubEndpointsPattern = "/v1/hub";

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
            Dictionary<string, string?>? more = null,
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
                    services.AddHubCore(configuration).AddDeskLinking();

                    foreach (var linkedApp in linkedApps ?? [])
                    {
                        services.AddSingleton<ILinkedApp>(linkedApp);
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

        public Task<HttpResponseMessage> OpenAsync(string app)
            => Client.GetAsync($"{HubEndpointsPattern}/{app}/open", Cancel);

        public async ValueTask DisposeAsync()
        {
            Client.Dispose();
            await host.StopAsync(Cancel);
            host.Dispose();
        }
    }
}
