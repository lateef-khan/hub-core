using System.Net;
using System.Net.Http.Json;

using AgentCore.Application.Configuration.Parsing;
using AgentCore.AspNetCore.DependencyInjection;

using HubCore.Tests.Desk;
using HubCore.TestKit;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

namespace HubCore.Tests.PublicChat;

/// <summary>
/// With the Desk added, every public turn goes through the Desk turn on whatever route the public chat is configured on:
/// a turn that is not a Desk turn is refused before AgentCore runs it.
/// </summary>
public sealed class PublicChatDeskTurnTests
{
    private const string Document = """
        apiVersion: agentcore/v1
        agents:
          items:
            - { id: helper, instructions: "answer" }
        entries:
          main: { agent: helper }
          support: { agent: helper }
        """;

    [Theory]
    [InlineData("main", null, "/v1/public/main/agui")]
    [InlineData("support", null, "/v1/public/support/agui")]
    [InlineData("support", "/v1/public/{entry}/widget", "/v1/public/support/widget")]
    public async Task ATurnWithoutTheDeskHeadersIsRefusedOnTheConfiguredRoute(string entry, string? pattern, string route)
    {
        var settings = new Dictionary<string, string?>
        {
            ["Chatwoot:BaseUrl"] = "http://chatwoot.test/",
            ["Chatwoot:AccountId"] = "2",
            ["Chatwoot:Bot:ApiAccessToken"] = TestDesk.BotToken,
            ["Chatwoot:Service:ApiAccessToken"] = TestDesk.ServiceToken,
            ["Desk:InboxIdentifier"] = TestDesk.Inbox,
            ["PublicChat:Entry"] = entry,
        };

        if (pattern is not null)
        {
            settings["PublicChat:Pattern"] = pattern;
        }

        using var host = await new HostBuilder()
            .ConfigureWebHost(web => web
                .UseTestServer()
                .ConfigureServices(services =>
                {
                    services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(settings).Build()).AddPublicChat().AddDesk();
                    services.AddRouting();
                    services.AddAgentCore(options =>
                    {
                        options.Configuration = ConfigurationLoader.LoadYaml(Document);
                        options.UseChatClients(_ => new NoModels());
                    });
                })
                .Configure(app =>
                {
                    app.UseRouting();
                    app.UseEndpoints(endpoints => endpoints.MapHubCore());
                }))
            .StartAsync(TestContext.Current.CancellationToken);

        var response = await host.GetTestClient().PostAsJsonAsync(
            route,
            new
            {
                threadId = "cw_any",
                runId = "run-1",
                messages = new[] { new { id = "u-1", role = "user", content = "hello" } },
            },
            TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Contains("Not a Desk turn.", await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken), StringComparison.Ordinal);
    }
}
