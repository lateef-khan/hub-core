using System.Net;

using HubCore.Tests.Desk;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Tests.Hosting;

/// <summary>
/// Believing the proxy about who is calling.
/// </summary>
public sealed class ProxyHeaderTests
{
    private const string Header = "X-Client-Address";
    private const string PublicRoute = "/v1/public/responses";

    [Fact]
    public async Task ReadsTheCallerFromTheConfiguredHeader()
    {
        using var host = await StartAsync(enabled: true, header: Header);

        var seen = await AddressSeenAsync(host, "203.0.113.7");

        Assert.Equal("203.0.113.7", seen);
    }

    [Fact]
    public async Task IgnoresTheHeaderWhenTurnedOff()
    {
        using var host = await StartAsync(enabled: false, header: Header);

        var seen = await AddressSeenAsync(host, "203.0.113.7");

        // Off is the default, and on a host reachable without a proxy it must stay that way: the
        // header is the caller's to write.
        Assert.NotEqual("203.0.113.7", seen);
    }

    [Fact]
    public async Task TurnedOnWithNoHeaderNamedStopsTheHostAtStartup()
    {
        var failure = await Assert.ThrowsAsync<OptionsValidationException>(
            () => StartAsync(enabled: true, header: null));

        Assert.Contains("ClientIpHeader", failure.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task GivesEachVisitorTheirOwnAllowance()
    {
        using var host = await StartAsync(enabled: true, header: Header, permits: 2);
        var client = host.GetTestClient();

        // One Visitor spends their allowance and is refused.
        Assert.Equal(HttpStatusCode.OK, (await GetPublicAsync(client, "198.51.100.1")).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await GetPublicAsync(client, "198.51.100.1")).StatusCode);
        Assert.Equal(HttpStatusCode.TooManyRequests, (await GetPublicAsync(client, "198.51.100.1")).StatusCode);

        // A second Visitor is untouched by the first. Without the forwarded header both would look
        // like the proxy and this would already be a 429.
        Assert.Equal(HttpStatusCode.OK, (await GetPublicAsync(client, "198.51.100.2")).StatusCode);
        Assert.Equal(HttpStatusCode.OK, (await GetPublicAsync(client, "198.51.100.2")).StatusCode);
        Assert.Equal(HttpStatusCode.TooManyRequests, (await GetPublicAsync(client, "198.51.100.2")).StatusCode);
    }

    [Fact]
    public async Task WithoutTheHeaderEveryoneSharesOneBucket()
    {
        using var host = await StartAsync(enabled: false, header: Header, permits: 2);
        var client = host.GetTestClient();

        await GetPublicAsync(client, "198.51.100.1");
        await GetPublicAsync(client, "198.51.100.1");

        // The behaviour this feature exists to fix: every Visitor behind the proxy shares its address.
        Assert.Equal(HttpStatusCode.TooManyRequests, (await GetPublicAsync(client, "198.51.100.2")).StatusCode);
    }

    private static Task<HttpResponseMessage> GetPublicAsync(HttpClient client, string clientIp)
    {
        var request = new HttpRequestMessage(HttpMethod.Get, PublicRoute);
        request.Headers.TryAddWithoutValidation(Header, clientIp);

        return client.SendAsync(request, TestContext.Current.CancellationToken);
    }

    private static async Task<string?> AddressSeenAsync(IHost host, string clientIp)
    {
        var request = new HttpRequestMessage(HttpMethod.Get, "/whoami");
        request.Headers.TryAddWithoutValidation(Header, clientIp);

        var response = await host.GetTestClient().SendAsync(request, TestContext.Current.CancellationToken);

        return await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken);
    }

    private static async Task<IHost> StartAsync(bool enabled, string? header, int permits = 100)
    {
        var settings = TestDesk.Settings(new Dictionary<string, string?>
        {
            ["ProxyHeaders:Enabled"] = enabled ? "true" : "false",
            ["ProxyHeaders:ClientIpHeader"] = header,
            ["PublicChat:PermitsPerWindow"] = permits.ToString(System.Globalization.CultureInfo.InvariantCulture),
            ["PublicChat:WindowSeconds"] = "60",
        });

        var configuration = new ConfigurationBuilder().AddInMemoryCollection(settings).Build();

        return await new HostBuilder()
            .ConfigureWebHost(web => web
                .UseTestServer()
                .ConfigureServices(services =>
                {
                    services.AddHubCore(configuration).AddProxyHeaders().AddPublicChat();
                    services.AddRouting();
                })
                .Configure(app =>
                {
                    app.UseProxyHeaders();
                    app.UseRateLimiter();
                    app.UseRouting();
                    app.UseEndpoints(endpoints =>
                    {
                        endpoints.MapGet(PublicRoute, () => Results.Ok("public"));
                        endpoints.MapGet(
                            "/whoami",
                            (HttpContext context) => Results.Content(context.Connection.RemoteIpAddress?.ToString() ?? ""));
                    });
                }))
            .StartAsync(TestContext.Current.CancellationToken);
    }
}
