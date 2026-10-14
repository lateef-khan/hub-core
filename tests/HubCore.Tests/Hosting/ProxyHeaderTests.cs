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

    private static async Task<string?> AddressSeenAsync(IHost host, string clientIp)
    {
        var request = new HttpRequestMessage(HttpMethod.Get, "/whoami");
        request.Headers.TryAddWithoutValidation(Header, clientIp);

        var response = await host.GetTestClient().SendAsync(request, TestContext.Current.CancellationToken);

        return await response.Content.ReadAsStringAsync(TestContext.Current.CancellationToken);
    }

    private static async Task<IHost> StartAsync(bool enabled, string? header)
    {
        var settings = new Dictionary<string, string?>
        {
            ["ProxyHeaders:Enabled"] = enabled ? "true" : "false",
            ["ProxyHeaders:ClientIpHeader"] = header,
        };

        var configuration = new ConfigurationBuilder().AddInMemoryCollection(settings).Build();

        return await new HostBuilder()
            .ConfigureWebHost(web => web
                .UseTestServer()
                .ConfigureServices(services =>
                {
                    services.AddHubCore(configuration).AddProxyHeaders();
                    services.AddRouting();
                })
                .Configure(app =>
                {
                    app.UseProxyHeaders();
                    app.UseRouting();
                    app.UseEndpoints(endpoints => endpoints.MapGet(
                        "/whoami",
                        (HttpContext context) => Results.Content(context.Connection.RemoteIpAddress?.ToString() ?? "")));
                }))
            .StartAsync(TestContext.Current.CancellationToken);
    }
}
