using System.Net;
using System.Security.Claims;

using AgentCore.Application.Configuration.Parsing;
using AgentCore.AspNetCore.DependencyInjection;
using AgentCore.AspNetCore.Endpoints;

using HubCore.Tests.Threads;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

namespace HubCore.Tests.Agents;

/// <summary>
/// The signed-in chat route names no entry, so the entry Agent picker chooses it. A route that names its entry, such as
/// the public chat, never reaches the picker.
/// </summary>
public sealed class EntryAgentHookTests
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
    public async Task ARouteThatNamesNoEntryRunsOnTheEntryThePickerPicks()
    {
        var picker = new FakeEntryAgentPicker("main");
        await using var world = await World.StartAsync(picker);

        var response = await world.TurnAsync();

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal(1, picker.Picks);
    }

    [Fact]
    public async Task ThePickerIsAskedAboutTheCallerOfTheRequest()
    {
        var picker = new FakeEntryAgentPicker("main");
        await using var world = await World.StartAsync(picker);

        await world.TurnAsync();

        Assert.Equal(World.OwnerId, picker.LastPrincipal!.FindFirstValue(ClaimTypes.NameIdentifier));
    }

    [Fact]
    public async Task APickerThatPicksNoneLeavesTheRouteWithNoEntryAndItIsRefused()
    {
        var picker = new FakeEntryAgentPicker(entry: null);
        await using var world = await World.StartAsync(picker);

        var response = await world.TurnAsync();

        Assert.Equal(HttpStatusCode.Forbidden, response.StatusCode);
        Assert.Contains("entry_refused", await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken), StringComparison.Ordinal);
        Assert.Equal(1, picker.Picks);
    }

    [Fact]
    public async Task ARouteThatNamesItsEntryNeverAsksThePicker()
    {
        var picker = new FakeEntryAgentPicker("main");
        await using var world = await World.StartAsync(picker);

        var response = await world.Client.PostAsync("/v1/public/main/agui", content: null, TestContext.Current.CancellationToken);

        Assert.NotEqual(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Equal(0, picker.Picks);
    }

    private sealed class World(IHost host) : IAsyncDisposable
    {
        public const string OwnerId = "user_owner";

        public HttpClient Client { get; } = host.GetTestClient();

        public ThreadCaller Owner { get; } = new(host.GetTestClient(), ThreadTestHost.PersonHeader(OwnerId));

        /// <summary>A turn of the owner's on the signed-in chat route, which names no entry.</summary>
        public async Task<HttpResponseMessage> TurnAsync()
        {
            var thread = await Owner.CreateThreadAsync();

            return await Owner.PostAsync(
                HubRoutes.ChatAgUiPattern + "?refusals=status",
                new
                {
                    threadId = thread,
                    runId = "run-1",
                    messages = new[] { new { id = "u-1", role = "user", content = "hello" } },
                });
        }

        public static async Task<World> StartAsync(FakeEntryAgentPicker picker)
        {
            var host = await ThreadTestHost.StartAsync(
                services =>
                {
                    services.AddSingleton(TestHybridCache.Create());
                    services.AddSingleton<IEntryAgentPicker>(picker);
                    services.AddHubCore(new ConfigurationBuilder().Build()).AddThreads().AddPublicChat();
                    services.AddAgentCore(options =>
                    {
                        options.Configuration = ConfigurationLoader.LoadYaml(Document);
                        options.UseChatClients(_ => new NoModels());
                        options.UseHubHooks();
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
