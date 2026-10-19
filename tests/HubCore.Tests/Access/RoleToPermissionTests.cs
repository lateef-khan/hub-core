using HubCore.Access;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

namespace HubCore.Tests.Access;

/// <summary>Which ERP roles mean which Permissions: only the roles the company named, and a turned-off or missing user holds nothing.</summary>
public sealed class RoleToPermissionTests
{
    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    [Theory]
    [InlineData("Role-Gold", Tier.Gold)]
    [InlineData("Role-Silver", Tier.Silver)]
    [InlineData("Role-Bronze", Tier.Bronze)]
    [InlineData("Billing Team", Tier.Billing)]
    public async Task EachRoleTheCompanyNamedGivesItsPermission(string role, Tier permission)
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, role);

        var access = await ResolveAsync(site, person);

        Assert.False(access.Banned);
        Assert.Equal([permission], access.Held);
    }

    [Fact]
    public async Task AnyOtherErpRoleMeansNothingAndRoleNamesAreCaseSensitive()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, "System Manager", "Sales User", "role-gold", "billing team");

        var access = await ResolveAsync(site, person);

        Assert.False(access.Banned);
        Assert.Empty(access.Held);
    }

    [Fact]
    public async Task ThePermissionsComeInTheOrderOfTheEnumWhateverOrderTheRolesAreInAndOnlyOnce()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, "Billing Team", "Role-Bronze", "Role-Gold", "Role-Bronze");

        var access = await ResolveAsync(site, person);

        Assert.Equal([Tier.Gold, Tier.Bronze, Tier.Billing], access.Held);
    }

    [Fact]
    public async Task ATurnedOffUserIsBannedAndHoldsNothing()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Off", enabled: false, "Role-Gold");

        var access = await ResolveAsync(site, person);

        Assert.True(access.Banned);
        Assert.Empty(access.Held);
    }

    [Fact]
    public async Task AUserTheErpDoesNotKnowIsBanned()
    {
        await using var site = await AccessSite.StartAsync();

        Assert.True((await ResolveAsync(site, Guid.NewGuid())).Banned);
    }

    private static async Task<PersonAccess<Tier>> ResolveAsync(AccessSite site, Guid person)
    {
        await using var scope = site.Services.CreateAsyncScope();
        return await scope.ServiceProvider.GetRequiredService<ErpAccessResolver<Tier>>().ResolveAsync(person, Cancel);
    }
}
