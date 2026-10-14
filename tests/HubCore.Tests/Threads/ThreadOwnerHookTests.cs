using System.Net;

using AgentCore.Application.Configuration.Parsing;
using AgentCore.Application.Hooks;
using AgentCore.Application.Hooks.Gates;
using AgentCore.AspNetCore.DependencyInjection;
using AgentCore.AspNetCore.Endpoints;

using HubCore.TestKit;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

namespace HubCore.Tests.Threads;

/// <summary>
/// The AG-UI routes answer a signed-in caller only for a thread they own, and answer anybody else as if the thread
/// did not exist (the thread-ownership rule of <see cref="ThreadOwnership"/>).
/// </summary>
public sealed class ThreadOwnerHookTests
{
    private const string Document = """
        apiVersion: agentcore/v1
        agents:
          items:
            - { id: helper, instructions: "answer" }
        entries:
          main: { agent: helper }
        """;

    [Fact]
    public async Task TheOwnerReadsTheThreadsTurns()
    {
        await using var world = await World.StartAsync();
        var thread = await world.Owner.CreateThreadAsync();

        var response = await world.Owner.GetAsync($"/agui/threads/{thread}/turns");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
    }

    [Fact]
    public async Task AnotherCallerGetsNotFoundForTheThreadsTurns()
    {
        await using var world = await World.StartAsync();
        var thread = await world.Owner.CreateThreadAsync();

        var response = await world.Stranger.GetAsync($"/agui/threads/{thread}/turns");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task ACallerSignedInAsNobodyGetsNotFoundForTheThreadsTurns()
    {
        await using var world = await World.StartAsync();
        var thread = await world.Owner.CreateThreadAsync();

        var response = await world.Anonymous.GetAsync($"/agui/threads/{thread}/turns");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task AnotherCallersTurnOnTheThreadIsRefusedAsNotFound()
    {
        await using var world = await World.StartAsync();
        var thread = await world.Owner.CreateThreadAsync();

        var response = await world.Stranger.PostAsync(
            HubRoutes.ChatAgUiPattern + "?refusals=status",
            new
            {
                threadId = thread,
                runId = "run-1",
                messages = new[] { new { id = "u-1", role = "user", content = "hello" } },
            });

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Contains("thread_not_found", await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken), StringComparison.Ordinal);
    }

    /// <summary>Chooses the one entry for a route that names none, as the entry Agent picker does in a host.</summary>
    private sealed class MainEntryHook : AgentHook
    {
        public override ValueTask BeforeEntryAsync(EntryGate gate, CancellationToken cancellationToken)
        {
            ArgumentNullException.ThrowIfNull(gate);

            if (gate.RequestedEntry is null)
            {
                gate.Choose("main");
            }

            return ValueTask.CompletedTask;
        }
    }

    private sealed class World(IHost host) : IAsyncDisposable
    {
        public ThreadCaller Owner { get; } = new(host.GetTestClient(), ThreadTestHost.PersonHeader(Guid.NewGuid().ToString()));

        public ThreadCaller Stranger { get; } = new(host.GetTestClient(), ThreadTestHost.PersonHeader(Guid.NewGuid().ToString()));

        public ThreadCaller Anonymous { get; } = new(host.GetTestClient(), who: null);

        public static async Task<World> StartAsync()
        {
            var host = await ThreadTestHost.StartAsync(
                services =>
                {
                    services.AddSingleton(TestHybridCache.Create());
                    services.AddHubCore(new ConfigurationBuilder().Build()).AddThreads();
                    services.AddAgentCore(options =>
                    {
                        options.Configuration = ConfigurationLoader.LoadYaml(Document);
                        options.UseChatClients(_ => new NoModels());
                        options.UseHooks(new MainEntryHook());
                    });
                },
                app =>
                {
                    app.UseAuthentication();
                    app.UseRouting();
                    app.UseAuthorization();
                    app.UseEndpoints(endpoints =>
                    {
                        endpoints.MapHubCore();
                        endpoints.MapAgUi(HubRoutes.ChatAgUiPattern);
                    });
                });

            return new World(host);
        }

        public async ValueTask DisposeAsync()
        {
            await host.StopAsync(TestContext.Current.CancellationToken);
            host.Dispose();
        }
    }
}
