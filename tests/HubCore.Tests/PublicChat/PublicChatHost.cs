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

/// <summary>The public chat routes as <c>MapHubCore</c> maps them, on a booted AgentCore.</summary>
internal static class PublicChatHost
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

    /// <summary>Starts a test server with the public chat added.</summary>
    /// <param name="settings">Configuration keys, such as <c>PublicChat:Entry</c>.</param>
    public static async Task<IHost> StartAsync(IReadOnlyDictionary<string, string?> settings)
    {
        return await new HostBuilder()
            .ConfigureWebHost(web => web
                .UseTestServer()
                .ConfigureServices(services =>
                {
                    services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(TestDesk.Settings(settings)).Build()).AddPublicChat();
                    services.AddRouting();

                    // The AG-UI handler resolves its entry through AgentCore's entry gate, so AgentCore must be booted.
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
    }
}
