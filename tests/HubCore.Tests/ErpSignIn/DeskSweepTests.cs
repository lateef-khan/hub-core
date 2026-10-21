using System.Net;

using HubCore.Chatwoot;
using HubCore.ErpSignIn;
using HubCore.Launcher;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

using static HubCore.Tests.Launcher.TestLauncher;

namespace HubCore.Tests.ErpSignIn;

/// <summary>
/// The Desk sweep against a fake ERP and a fake Chatwoot. The Chatwoot account (the saved <c>agents</c> reply) holds the
/// administrator 1 and the agents 2 and 3.
/// </summary>
public sealed class DeskSweepTests
{
    private const string DeskRole = "Support Team";
    private static readonly string Ann = Guid.NewGuid().ToString();
    private static readonly string Bob = Guid.NewGuid().ToString();

    [Fact]
    public async Task APersonWhoStillHoldsTheRoleIsLeftInAndTheAdministratorNoPersonHoldsIsNeverChecked()
    {
        await using var world = World.Start(
            new FakeErp.ErpUserDoc("ann@example.test", "Ann", Enabled: true, [DeskRole], Ann),
            new FakeErp.ErpUserDoc("bob@example.test", "Bob", Enabled: true, [DeskRole], Bob));

        var removed = await world.SweepAsync();

        Assert.Empty(removed);
        Assert.Empty(world.Deletes);
        Assert.Equal([true, true], [world.Links.All.Single(l => l.ExternalId == "2").Ready, world.Links.All.Single(l => l.ExternalId == "3").Ready]);
    }

    [Fact]
    public async Task ATurnedOffUserLeavesTheAccountAndTheirLinkIsNoLongerReady()
    {
        await using var world = World.Start(
            new FakeErp.ErpUserDoc("ann@example.test", "Ann", Enabled: true, [DeskRole], Ann),
            new FakeErp.ErpUserDoc("bob@example.test", "Bob", Enabled: false, [DeskRole], Bob));

        var removed = await world.SweepAsync();

        Assert.Equal([3], removed);
        Assert.Equal([$"{Platform}/accounts/2/account_users"], world.Deletes.Select(d => d.Url));
        Assert.Equal("""{"user_id":3}""", world.Deletes.Single().Body);
        Assert.Equal(new LinkedUser(Bob, HubApps.Desk, "3", Ready: false), world.Links.All.Single(l => l.ExternalId == "3"));
        Assert.True(world.Links.All.Single(l => l.ExternalId == "2").Ready);
    }

    [Fact]
    public async Task AUserTheErpDoesNotKnowAndAUserWhoLostTheRoleBothLeave()
    {
        await using var world = World.Start(new FakeErp.ErpUserDoc("ann@example.test", "Ann", Enabled: true, ["Sales User"], Ann));

        Assert.Equal([2, 3], await world.SweepAsync());
        Assert.All(world.Links.All, link => Assert.False(link.Ready));
    }

    [Fact]
    public async Task WhenTheErpCannotAnswerNobodyIsTakenOut()
    {
        await using var world = World.Start(erpDown: true);

        Assert.Empty(await world.SweepAsync());
        Assert.Empty(world.Deletes);
        Assert.All(world.Links.All, link => Assert.True(link.Ready));
    }

    [Fact]
    public async Task APersonWhoGetsTheRoleBackIsPutBackInTheAccountOnTheNextDeskOpen()
    {
        await using var world = World.Start(new FakeErp.ErpUserDoc("bob@example.test", "Bob", Enabled: true, [], Bob));
        await world.SweepAsync();
        Assert.False(world.Links.All.Single(l => l.ExternalId == "3").Ready);

        await using var scope = world.Services.CreateAsyncScope();
        var state = await scope.ServiceProvider.GetRequiredService<LinkPerson>().RunAsync(Bob, HubApps.Desk, Cancel);

        Assert.Equal(LinkState.Ready, state);
        Assert.True(world.Links.All.Single(l => l.ExternalId == "3").Ready);
    }

    [Fact]
    public async Task ARemoveThatFailsIsTriedAgainAtTheNextPassBecauseTheUserIsStillAMember()
    {
        await using var world = World.Start(
            deleteStatus: HttpStatusCode.InternalServerError,
            erpUsers:
            [
                new FakeErp.ErpUserDoc("ann@example.test", "Ann", Enabled: true, [DeskRole], Ann),
                new FakeErp.ErpUserDoc("bob@example.test", "Bob", Enabled: false, [DeskRole], Bob),
            ]);

        Assert.Empty(await world.SweepAsync());
        Assert.False(world.Links.All.Single(l => l.ExternalId == "3").Ready);

        world.DeleteStatus = HttpStatusCode.OK;

        Assert.Equal([3], await world.SweepAsync());
    }

    [Fact]
    public async Task TheHostedSweepRunsWhenTheHostStarts()
    {
        await using var world = World.Start(new FakeErp.ErpUserDoc("bob@example.test", "Bob", Enabled: false, [DeskRole], Bob));

        await world.StartHostedServicesAsync();

        Assert.True(await world.WaitForDeleteAsync(userId: 3));
        Assert.Equal(new LinkedUser(Bob, HubApps.Desk, "3", Ready: false), world.Links.All.Single(l => l.ExternalId == "3"));
    }

    private sealed class World : IAsyncDisposable
    {
        private readonly ServiceProvider provider;
        private readonly Chatwoot chatwoot;

        private World(ServiceProvider provider, InMemoryLinkedUserStore links, Chatwoot chatwoot)
        {
            this.provider = provider;
            Links = links;
            this.chatwoot = chatwoot;
        }

        public InMemoryLinkedUserStore Links { get; }

        public IServiceProvider Services => provider;

        public HttpStatusCode DeleteStatus { get => chatwoot.DeleteStatus; set => chatwoot.DeleteStatus = value; }

        public IReadOnlyList<(string Url, string Body)> Deletes => chatwoot.Deletes;

        public static World Start(params FakeErp.ErpUserDoc[] erpUsers) => Start(erpDown: false, HttpStatusCode.OK, erpUsers);

        public static World Start(bool erpDown) => Start(erpDown, HttpStatusCode.OK, []);

        public static World Start(HttpStatusCode deleteStatus, FakeErp.ErpUserDoc[] erpUsers) => Start(erpDown: false, deleteStatus, erpUsers);

        private static World Start(bool erpDown, HttpStatusCode deleteStatus, FakeErp.ErpUserDoc[] erpUsers)
        {
            var erp = new FakeErp("http://erp.test", "hub-test", "a-client-secret-of-at-least-32-characters") { Down = erpDown };
            erp.Users.AddRange(erpUsers);
            var chat = new Chatwoot { DeleteStatus = deleteStatus };
            var links = new InMemoryLinkedUserStore();
            links.SaveAsync(new LinkedUser(Ann, HubApps.Desk, "2", Ready: true), Cancel).GetAwaiter().GetResult();
            links.SaveAsync(new LinkedUser(Bob, HubApps.Desk, "3", Ready: true), Cancel).GetAwaiter().GetResult();

            var settings = Settings(new Dictionary<string, string?>
            {
                ["Auth:Erp:Authority"] = "http://erp.test",
                ["Auth:Erp:ClientId"] = "hub-test",
                ["Auth:Erp:ClientSecret"] = "a-client-secret-of-at-least-32-characters",
                ["Auth:Erp:ApiKey"] = "key-1",
                ["Auth:Erp:ApiSecret"] = "secret-1",
            });
            var services = new ServiceCollection();
            services.AddLogging();
            services.AddRouting();
            services.AddSingleton<IHostEnvironment>(new FakeHostEnvironment());
            services.ConfigureHttpClientDefaults(client => client.ConfigurePrimaryHttpMessageHandler(
                () => new Split(chat, erp)));

            var hub = services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(settings).Build());
            hub.AddErpSignIn().AddErpDeskSweep(DeskRole);
            services.AddSingleton<ILinkedUserStore>(links);
            services.AddSingleton<IPersonDirectory>(new FakePersonDirectory());
            services.AddSingleton<IEntryAgentPicker>(new FakeEntryAgentPicker("main"));

            return new World(services.BuildServiceProvider(), links, chat);
        }

        public async Task<IReadOnlyList<int>> SweepAsync()
        {
            await using var scope = provider.CreateAsyncScope();

            return await scope.ServiceProvider.GetRequiredService<DeskSweep>().RunAsync(Cancel);
        }

        public async Task StartHostedServicesAsync()
        {
            foreach (var service in provider.GetServices<IHostedService>().OfType<DeskSweepService>())
            {
                await service.StartAsync(Cancel);
            }
        }

        public async Task<bool> WaitForDeleteAsync(int userId)
        {
            var body = $$"""{"user_id":{{userId}}}""";

            for (var wait = 0; wait < 100 && !chatwoot.Deletes.ToArray().Any(d => d.Body == body); wait++)
            {
                await Task.Delay(50, Cancel);
            }

            return chatwoot.Deletes.ToArray().Any(d => d.Body == body);
        }

        public ValueTask DisposeAsync() => provider.DisposeAsync();
    }

    /// <summary>Sends each request to the fake Chatwoot or the fake ERP, by host.</summary>
    private sealed class Split(Chatwoot chat, FakeErp erp) : HttpMessageHandler
    {
        private readonly HttpMessageInvoker chatwoot = new(chat);
        private readonly HttpMessageInvoker erpSite = new(erp);

        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
            => (request.RequestUri!.Host == "erp.test" ? erpSite : chatwoot).SendAsync(request, cancellationToken);
    }

    /// <summary>A Chatwoot whose account holds the administrator 1 and the agents 2 and 3.</summary>
    private sealed class Chatwoot : HttpMessageHandler
    {
        public HttpStatusCode DeleteStatus { get; set; } = HttpStatusCode.OK;

        public List<(string Url, string Body)> Deletes { get; } = [];

        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            var path = request.RequestUri!.AbsolutePath;

            if (request.Method == HttpMethod.Delete && path.EndsWith("/account_users", StringComparison.Ordinal))
            {
                Deletes.Add((request.RequestUri.ToString(), await request.Content!.ReadAsStringAsync(cancellationToken)));

                return new HttpResponseMessage(DeleteStatus);
            }

            var payload = path switch
            {
                _ when path.EndsWith("/agents", StringComparison.Ordinal) => "agents",
                _ when path.EndsWith("/inbox_members", StringComparison.Ordinal) => "inbox_members",
                _ => null,
            };

            return payload is null
                ? new HttpResponseMessage(HttpStatusCode.NotFound)
                : new HttpResponseMessage(HttpStatusCode.OK)
                {
                    Content = new StringContent(
                        await File.ReadAllTextAsync(Path.Combine(AppContext.BaseDirectory, "Launcher", "Payloads", payload + ".json"), cancellationToken),
                        System.Text.Encoding.UTF8,
                        "application/json"),
                };
        }
    }

    private sealed class FakeHostEnvironment : IHostEnvironment
    {
        public string EnvironmentName { get; set; } = "Test";

        public string ApplicationName { get; set; } = "Test";

        public string ContentRootPath { get; set; } = AppContext.BaseDirectory;

        public Microsoft.Extensions.FileProviders.IFileProvider ContentRootFileProvider { get; set; } = new Microsoft.Extensions.FileProviders.NullFileProvider();
    }
}
