using System.Net;
using System.Net.WebSockets;

using AgentCore.Application.Configuration.Parsing;
using AgentCore.AspNetCore.DependencyInjection;
using AgentCore.AspNetCore.Voice.Routing;

using HubCore.Tests.Desk;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Hosting.Server;
using Microsoft.AspNetCore.Hosting.Server.Features;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

using Xunit;

namespace HubCore.Tests.Calls;

/// <summary>
/// A host wired as the README wires it: <c>AddPhone</c> and <c>MapHubCore</c> and no line for the call socket. The Phone
/// System posts its webhook to <c>/v1/phone/call</c>, so that address must answer from the call route itself.
/// </summary>
public sealed class PhoneCallRouteTests
{
    private const string Document = """
        apiVersion: agentcore/v1
        agents:
          items:
            - { id: helper, instructions: "answer" }
        entries:
          phone: { agent: helper }
        """;

    [Fact]
    public async Task WithAddPhoneAnUnsignedCallIsRefusedByTheCallRouteItself()
    {
        await using var app = await StartAsync(addPhone: true);

        var response = await app.GetTestClient().PostAsync("/v1/phone/call", new StringContent("{}"), TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
    }

    [Fact]
    public async Task WithoutAddPhoneNoCallRouteIsMapped()
    {
        await using var app = await StartAsync(addPhone: false);

        var response = await app.GetTestClient().PostAsync("/v1/phone/call", new StringContent("{}"), TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task AHostThatMapsTheCallRouteAgainDoesNotStart()
    {
        var error = await Assert.ThrowsAsync<InvalidOperationException>(
            () => StartAsync(addPhone: true, alsoMap: app => app.MapCall()));

        Assert.Contains($"'{HubRoutes.PhoneCallPattern}' is mapped twice", error.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task AHostThatMapsTheCallRouteOnAnotherAddressStarts()
    {
        await using var app = await StartAsync(addPhone: true, alsoMap: app => app.MapCall("/v1/{entry}/voice"));

        var response = await app.GetTestClient().PostAsync("/v1/phone/voice", new StringContent("{}"), TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
    }

    [Fact]
    public async Task WithAddPhoneTheAppAcceptsWebSockets()
    {
        await using var app = await StartAsync(addPhone: true, kestrel: true);

        using var socket = new ClientWebSocket();
        await socket.ConnectAsync(new Uri(SocketAddress(app) + "/probe"), TestContext.Current.CancellationToken);

        Assert.Equal(WebSocketState.Open, socket.State);
    }

    [Fact]
    public async Task WithoutAddPhoneTheAppAcceptsNoWebSockets()
    {
        await using var app = await StartAsync(addPhone: false, kestrel: true);

        using var socket = new ClientWebSocket();
        await Assert.ThrowsAsync<WebSocketException>(
            () => socket.ConnectAsync(new Uri(SocketAddress(app) + "/probe"), TestContext.Current.CancellationToken));
    }

    private static string SocketAddress(WebApplication app)
        => app.Services.GetRequiredService<IServer>().Features.Get<IServerAddressesFeature>()!.Addresses.First()
            .Replace("http://", "ws://", StringComparison.Ordinal);

    private static async Task<WebApplication> StartAsync(bool addPhone, Action<WebApplication>? alsoMap = null, bool kestrel = false)
    {
        var builder = WebApplication.CreateBuilder();

        if (kestrel)
        {
            builder.WebHost.UseUrls("http://127.0.0.1:0");
        }
        else
        {
            builder.WebHost.UseTestServer();
        }

        builder.Configuration.AddInMemoryCollection(TestDesk.Settings(new Dictionary<string, string?> { ["Desk:PhoneInboxId"] = "1" }));
        builder.Services.AddAgentCore(options =>
        {
            options.Configuration = ConfigurationLoader.LoadYaml(Document);
            options.UseChatClients(_ => new NoModels());
        });
        builder.Services.AddFakeAuth(caller: null);
        builder.Services.AddAuthorization();
        builder.Services.AddSingleton(TestHybridCache.Create());

        var hub = builder.Services.AddHubCore(builder.Configuration);

        if (addPhone)
        {
            hub.AddPhone();
            builder.Services.AddSingleton<IPhoneSystem>(new FakePhoneSystem());
        }

        var app = builder.Build();

        app.UseAuthentication();
        app.UseAuthorization();
        app.MapHubCore();
        app.Map("/probe", async http =>
        {
            if (!http.WebSockets.IsWebSocketRequest)
            {
                http.Response.StatusCode = StatusCodes.Status400BadRequest;
                return;
            }

            using var socket = await http.WebSockets.AcceptWebSocketAsync();
            await socket.CloseAsync(WebSocketCloseStatus.NormalClosure, null, http.RequestAborted);
        }).AllowAnonymous();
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

        return app;
    }
}
