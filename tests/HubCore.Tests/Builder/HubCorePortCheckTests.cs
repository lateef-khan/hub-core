using HubCore.Builder;
using HubCore.TestKit.Fakes;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

namespace HubCore.Tests.Builder;

/// <summary>A feature's ports are checked when the host starts.</summary>
public sealed class HubCorePortCheckTests
{
    [Fact]
    public async Task AMissingPortStopsTheHost()
    {
        using var host = Host(_ => { });

        var error = await Assert.ThrowsAsync<InvalidOperationException>(() => host.StartAsync(TestContext.Current.CancellationToken));

        Assert.Equal("Hub Core: Launcher needs IPersonDirectory. Call builder.UsePersonDirectory<T>().", error.Message);
    }

    [Fact]
    public async Task ARegisteredPortLetsTheHostStart()
    {
        using var host = Host(hub => hub.UsePersonDirectory<FakePersonDirectory>());

        await host.StartAsync(TestContext.Current.CancellationToken);
        await host.StopAsync(TestContext.Current.CancellationToken);
    }

    private static IHost Host(Action<IHubCoreBuilder> ports)
    {
        var builder = Microsoft.Extensions.Hosting.Host.CreateApplicationBuilder();
        var hub = builder.Services.AddHubCore(new ConfigurationBuilder().Build());

        hub.RequirePort<IPersonDirectory>("Launcher");
        ports(hub);

        return builder.Build();
    }
}
