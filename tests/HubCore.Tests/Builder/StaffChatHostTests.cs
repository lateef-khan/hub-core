using System.Net;

using AgentCore.Application.Configuration.Parsing;
using AgentCore.AspNetCore.DependencyInjection;
using AgentCore.Hosting;

using HubCore.Tests.Desk;
using HubCore.Tests.Threads;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

using Xunit;

namespace HubCore.Tests.Builder;

/// <summary>
/// A host wired as the README wires it: Hub Core maps the signed-in chat, so the entry Agent picker decides every
/// Person's chat, and a Person reaches only their own threads, on both chat routes.
/// </summary>
public sealed class StaffChatHostTests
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
    public async Task APersonThePickerGivesNoAgentCannotChatOnEitherRoute()
    {
        await using var host = await StartAsync(new FakeEntryAgentPicker(entry: null));

        var agUi = await host.Owner.PostAsync(HubRoutes.ChatAgUiPattern + "?refusals=status", AgUiTurn(await host.Owner.CreateThreadAsync()));
        var responses = await host.Owner.PostAsync(HubRoutes.ChatResponsesPattern, ResponsesTurn(conversation: null));

        Assert.Equal((HttpStatusCode.Forbidden, HttpStatusCode.Forbidden), (agUi.StatusCode, responses.StatusCode));
    }

    [Fact]
    public async Task ARouteThatNamesItsEntryIsNotAChatRoute()
    {
        var picker = new FakeEntryAgentPicker(entry: null);
        await using var host = await StartAsync(picker);

        var response = await host.Owner.PostAsync("/agui/main?refusals=status", AgUiTurn("a-thread"));

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Equal(0, picker.Picks);
    }

    [Fact]
    public async Task AnotherPersonCannotContinueTheThreadOnTheAgUiRoute()
    {
        await using var host = await StartAsync(new FakeEntryAgentPicker("main"));
        var thread = await host.Owner.CreateThreadAsync();

        var response = await host.Stranger.PostAsync(HubRoutes.ChatAgUiPattern + "?refusals=status", AgUiTurn(thread));

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Contains("thread_not_found", await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken), StringComparison.Ordinal);
    }

    [Fact]
    public async Task AnotherPersonCannotContinueTheThreadOnTheResponsesRoute()
    {
        await using var host = await StartAsync(new FakeEntryAgentPicker("main"));
        var thread = await host.Owner.CreateThreadAsync();

        var response = await host.Stranger.PostAsync(HubRoutes.ChatResponsesPattern, ResponsesTurn(thread));

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Contains("No such thread.", await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken), StringComparison.Ordinal);
    }

    [Fact]
    public async Task AHostThatAlsoMapsAgentCoresDefaultChatRoutesDoesNotStart()
    {
        var error = await Assert.ThrowsAsync<InvalidOperationException>(
            () => StartAsync(new FakeEntryAgentPicker("main"), app => app.MapAgentCoreHost()));

        Assert.Contains("'/agui/{entry}'", error.Message, StringComparison.Ordinal);
        Assert.Contains("'/v1/{entry}/responses'", error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task AHostThatMapsTheChatRoutesASecondTimeDoesNotStart()
    {
        var error = await Assert.ThrowsAsync<InvalidOperationException>(
            () => StartAsync(
                new FakeEntryAgentPicker("main"),
                app => app.MapAgentCoreHost(HubRoutes.ChatResponsesPattern, agUiPattern: HubRoutes.ChatAgUiPattern)));

        Assert.Contains($"'{HubRoutes.ChatAgUiPattern}' is mapped twice", error.Message, StringComparison.Ordinal);
    }

    private static object AgUiTurn(string thread) => new
    {
        threadId = thread,
        runId = "run-1",
        messages = new[] { new { id = "u-1", role = "user", content = "hello" } },
    };

    private static object ResponsesTurn(string? conversation) => new { input = "hello", stream = false, conversation };

    private static async Task<Host> StartAsync(FakeEntryAgentPicker picker, Action<WebApplication>? alsoMap = null)
    {
        var builder = WebApplication.CreateBuilder();
        builder.WebHost.UseTestServer();

        builder.Configuration.AddInMemoryCollection(TestDesk.Settings());
        builder.Services.AddAgentCore(options =>
        {
            options.Configuration = ConfigurationLoader.LoadYaml(Document);
            options.UseChatClients(_ => new NoModels());
        });
        builder.Services.AddFakeAuth(ThreadTestHost.CallerOf);
        builder.Services.AddAuthorization();
        builder.Services.AddSingleton(TestHybridCache.Create());

        builder.Services
            .AddHubCore(builder.Configuration)
            .AddThreads()
            .AddPublicChat();
        builder.Services.AddSingleton<IEntryAgentPicker>(picker);

        var app = builder.Build();

        app.UseAuthentication();
        app.UseAuthorization();
        app.UseRateLimiter();
        app.MapHubCore();
        alsoMap?.Invoke(app);

        try
        {
            await app.StartAsync(TestContext.Current.CancellationToken);
        }
        catch
        {
            await app.DisposeAsync();
            throw;
        }

        return new Host(app);
    }

    private sealed class Host(WebApplication app) : IAsyncDisposable
    {
        public ThreadCaller Owner { get; } = new(app.GetTestClient(), ThreadTestHost.PersonHeader("user_owner"));

        public ThreadCaller Stranger { get; } = new(app.GetTestClient(), ThreadTestHost.PersonHeader("user_stranger"));

        public async ValueTask DisposeAsync()
        {
            await app.StopAsync(TestContext.Current.CancellationToken);
            await app.DisposeAsync();
        }
    }
}
