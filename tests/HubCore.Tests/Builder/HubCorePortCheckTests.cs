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

    // The ring alert needs a Person directory and a Linked user store, but only where the phone is on.
    [Fact]
    public async Task HandoffsWithoutThePhoneNeedNeitherPersonDirectoryNorLinkedUserStore()
    {
        using var host = PhoneHost(phone: false, hub => hub.AddHandoffs());

        await host.StartAsync(TestContext.Current.CancellationToken);
        await host.StopAsync(TestContext.Current.CancellationToken);
    }

    [Theory]
    [InlineData(true)]
    [InlineData(false)]
    public async Task HandoffsWithThePhoneNeedPersonDirectoryAndLinkedUserStoreInEitherOrderOfAdding(bool handoffsFirst)
    {
        using var host = PhoneHost(phone: true, hub => _ = handoffsFirst ? hub.AddHandoffs().AddPhone() : hub.AddPhone().AddHandoffs());

        var error = await Assert.ThrowsAsync<InvalidOperationException>(() => host.StartAsync(TestContext.Current.CancellationToken));

        Assert.Equal(
            [
                "Hub Core: Handoffs needs IPersonDirectory. Call builder.UsePersonDirectory<T>().",
                "Hub Core: Handoffs needs ILinkedUserStore. Call builder.UseLinkedUserStore<T>().",
            ],
            error.Message.Split(Environment.NewLine));
    }

    [Fact]
    public async Task HandoffsWithThePhoneStartOnceBothPortsAreRegistered()
    {
        using var host = PhoneHost(
            phone: true,
            hub =>
            {
                hub.AddHandoffs().AddPhone().UsePersonDirectory<FakePersonDirectory>().UseLinkedUserStore<InMemoryLinkedUserStore>();
            });

        await host.StartAsync(TestContext.Current.CancellationToken);
        await host.StopAsync(TestContext.Current.CancellationToken);
    }

    private static IHost PhoneHost(bool phone, Action<IHubCoreBuilder> features)
    {
        var settings = new Dictionary<string, string?>
        {
            ["Chatwoot:BaseUrl"] = "http://chatwoot.test/",
            ["Chatwoot:AccountId"] = "2",
            ["Chatwoot:Bot:ApiAccessToken"] = "bot-token",
            ["Chatwoot:Service:ApiAccessToken"] = "service-token",
            ["Desk:InboxIdentifier"] = "inbox-key",
            ["Desk:InboxId"] = "2",
            ["Desk:PhoneInboxId"] = "1",
        };

        var builder = Microsoft.Extensions.Hosting.Host.CreateApplicationBuilder();
        builder.Services.AddSingleton(HubCore.TestKit.TestHybridCache.Create());
        var hub = builder.Services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(settings).Build());

        if (phone)
        {
            hub.UsePhoneSystem<FakePhoneSystem>();
        }

        features(hub);

        return builder.Build();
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
