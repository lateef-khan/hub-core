using System.Security.Claims;

using HubCore.Access;
using HubCore.TestKit.Fakes;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

using Xunit;

namespace HubCore.Tests.Access;

/// <summary>Which AgentCore entry a Person's chat runs: the strongest Agent their Permissions hold, unless the company replaces the picker.</summary>
public sealed class EntryAgentPickerTests
{
    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    [Theory]
    [InlineData(new[] { Tier.Bronze }, "gamma")]
    [InlineData(new[] { Tier.Silver }, "beta")]
    [InlineData(new[] { Tier.Bronze, Tier.Gold }, "alpha")]
    [InlineData(new[] { Tier.Billing, Tier.Silver, Tier.Bronze }, "beta")]
    public async Task TheStrongestAgentHeldPicksTheEntry(Tier[] held, string entry)
    {
        await using var provider = Build();

        Assert.Equal(entry, await PickAsync(provider, held));
    }

    [Fact]
    public async Task ACallerWithNoAgentPermissionPicksNoEntry()
    {
        await using var provider = Build();

        Assert.Null(await PickAsync(provider, [Tier.Billing]));
        Assert.Null(await PickAsync(provider, []));
    }

    [Fact]
    public async Task APickerTheCompanyRegistersBeforeReplacesIt()
    {
        await using var provider = Build(services => services.AddHubCore(Configuration).UseEntryAgentPicker<FixedPicker>().AddErpAccess<Tier>(TierAccess.Configure));

        Assert.Equal("fixed", await PickAsync(provider, [Tier.Gold]));
    }

    [Fact]
    public async Task APickerTheCompanyRegistersAfterReplacesIt()
    {
        await using var provider = Build(services => services.AddHubCore(Configuration).AddErpAccess<Tier>(TierAccess.Configure).UseEntryAgentPicker<FixedPicker>());

        Assert.Equal("fixed", await PickAsync(provider, [Tier.Gold]));
    }

    private static IConfiguration Configuration { get; } = new ConfigurationBuilder().AddInMemoryCollection(AccessSite.Settings("http://erp.test")).Build();

    private static ServiceProvider Build(Action<IServiceCollection>? register = null)
    {
        var services = new ServiceCollection();
        services.AddLogging();

        if (register is null)
        {
            services.AddHubCore(Configuration).AddErpAccess<Tier>(TierAccess.Configure);
        }
        else
        {
            register(services);
        }

        return services.BuildServiceProvider();
    }

    private static async Task<string?> PickAsync(ServiceProvider provider, Tier[] held)
    {
        await using var scope = provider.CreateAsyncScope();
        var user = new ClaimsPrincipal(new ClaimsIdentity(
            held.Select(tier => new Claim(ErpAccessClaims.PermissionClaimType, TierAccess.KeyOf(tier))),
            ErpAccessClaims.IdentityType));

        return await scope.ServiceProvider.GetRequiredService<IEntryAgentPicker>().PickAsync(user, Cancel);
    }

    private sealed class FixedPicker : IEntryAgentPicker
    {
        public ValueTask<string?> PickAsync(ClaimsPrincipal principal, CancellationToken cancellationToken) => ValueTask.FromResult<string?>("fixed");
    }
}
