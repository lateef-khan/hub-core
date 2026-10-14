using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;

using HubCore.TestKit.Fakes;

using Xunit;

using static HubCore.Tests.Launcher.TestLauncher;

namespace HubCore.Tests.Launcher;

/// <summary>What <c>AddLauncher</c> reads from configuration: each Desk identity's own token, checked at startup.</summary>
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

    private static async Task<IHost> StartAsync(Dictionary<string, string?> settings)
        => await new HostBuilder()
            .ConfigureServices(services =>
            {
                services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(settings).Build()).AddLauncher();
                services.AddSingleton<ILinkedUserStore>(new InMemoryLinkedUserStore());
                services.AddSingleton<IPersonDirectory>(new FakePersonDirectory());
                services.AddSingleton<IEntryAgentPicker>(new FakeEntryAgentPicker("main"));
            })
            .StartAsync(Cancel);
}
