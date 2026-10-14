using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;

using HubCore.Launcher;
using HubCore.TestKit.Fakes;

using Xunit;

using static HubCore.Tests.Launcher.TestLauncher;

namespace HubCore.Tests.Launcher;

/// <summary>
/// What <c>AddLauncher</c> checks at startup: each Desk identity's own token, and one Linked app per id, one kind of app per user group.
/// </summary>
public sealed class LauncherWiringTests
{
    [Theory]
    [InlineData("Chatwoot:Platform:PlatformToken")]
    [InlineData("Chatwoot:Admin:ApiAccessToken")]
    public async Task AnIdentityWithoutTheTokenItsCallsNeedStopsTheHostNamingTheSetting(string setting)
    {
        var settings = Settings();
        settings.Remove(setting);

        var failure = await Assert.ThrowsAsync<OptionsValidationException>(() => StartAsync(settings));

        Assert.Contains($"{setting} is required.", failure.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task TwoLinkedAppsWithOneIdStopTheHostNamingTheId()
    {
        var failure = await Assert.ThrowsAsync<InvalidOperationException>(
            () => StartAsync(Settings(), new FakeLinkedApp("erp", "ERP"), new FakeLinkedApp("erp", "Stock")));

        Assert.Equal("Hub Core: Linked app id \"erp\" is used twice.", failure.Message);
    }

    [Fact]
    public async Task ALinkedAppWithTheDesksIdStopsTheHost()
    {
        var failure = await Assert.ThrowsAsync<InvalidOperationException>(
            () => StartAsync(Settings(), new FakeLinkedApp("erp", "ERP"), new FakeLinkedApp("desk", "Help desk")));

        Assert.Equal("Hub Core: Linked app id \"desk\" is reserved for the Desk.", failure.Message);
    }

    [Fact]
    public async Task OneUserGroupWithTwoKindsOfAppStopsTheHostNamingTheGroup()
    {
        var failure = await Assert.ThrowsAsync<InvalidOperationException>(
            () => StartAsync(
                Settings(),
                hub => hub.AddFrappeApp("erp", "ERP", "/desk"),
                new FakeLinkedApp("crm", "CRM") { UserGroup = "frappe:http://erp.test" }));

        Assert.Equal(
            "Hub Core: Linked apps \"erp\", \"crm\" share user group \"frappe:http://erp.test\" but are different kinds of app.",
            failure.Message);
    }

    private static Task<IHost> StartAsync(Dictionary<string, string?> settings, params FakeLinkedApp[] linkedApps)
        => StartAsync(settings, plugs: null, linkedApps);

    private static async Task<IHost> StartAsync(
        Dictionary<string, string?> settings, Action<HubCore.Builder.IHubCoreBuilder>? plugs, params FakeLinkedApp[] linkedApps)
        => await new HostBuilder()
            .ConfigureServices(services =>
            {
                var hub = services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(settings).Build()).AddLauncher();
                plugs?.Invoke(hub);

                foreach (var linkedApp in linkedApps)
                {
                    services.AddSingleton<ILinkedApp>(linkedApp);
                }

                services.AddSingleton<ILinkedUserStore>(new InMemoryLinkedUserStore());
                services.AddSingleton<IPersonDirectory>(new FakePersonDirectory());
                services.AddSingleton<IEntryAgentPicker>(new FakeEntryAgentPicker("main"));
            })
            .StartAsync(Cancel);
}
