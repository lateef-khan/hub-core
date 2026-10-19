using System.Net;
using System.Security.Claims;

using HubCore.Access;
using HubCore.Launcher;

using Microsoft.AspNetCore.Authorization;
using Microsoft.Extensions.DependencyInjection;

using Xunit;

namespace HubCore.Tests.Access;

/// <summary>What a route asks for with <c>RequirePermission</c>, and the policy that lets a Person open the Desk.</summary>
public sealed class PolicyTests
{
    public static TheoryData<Tier> Every => [.. Enum.GetValues<Tier>()];

    private static string RoleOf(Tier tier) => tier == Tier.Billing ? "Billing Team" : $"Role-{tier}";

    [Theory]
    [MemberData(nameof(Every))]
    public async Task EachPermissionOpensItsOwnGateAndNoOther(Tier held)
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, RoleOf(held));
        await site.SignInAsync(person);

        foreach (var tier in Enum.GetValues<Tier>())
        {
            var response = await site.Browser.GetAsync($"/v1/gate/{tier}", navigate: false);

            Assert.Equal(tier == held ? HttpStatusCode.OK : HttpStatusCode.Forbidden, response.StatusCode);
        }
    }

    [Theory]
    [InlineData("Role-Gold", HttpStatusCode.OK)]
    [InlineData("Role-Silver", HttpStatusCode.OK)]
    [InlineData("Role-Bronze", HttpStatusCode.Forbidden)]
    public async Task AnyOfThePermissionsASiteListsWillDo(string role, HttpStatusCode answer)
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, role);
        await site.SignInAsync(person);

        var response = await site.Browser.GetAsync("/v1/gate/gold-or-silver", navigate: false);

        Assert.Equal(answer, response.StatusCode);
    }

    [Theory]
    [InlineData(Tier.Silver, "permission:tier.silver")]
    [InlineData(Tier.Gold, "permission:Gold")]
    public async Task APolicyIsNamedByThePermissionsKey(Tier tier, string name)
    {
        await using var site = await AccessSite.StartAsync();

        var policy = await site.Services.GetRequiredService<IAuthorizationPolicyProvider>().GetPolicyAsync(name);

        Assert.Equal(name, ErpAccessClaims.PolicyOf(tier));
        Assert.NotNull(policy);
    }

    [Theory]
    [InlineData(Tier.Billing, true)]
    [InlineData(Tier.Gold, false)]
    public async Task OnlyThePersonWithTheDeskPermissionMayOpenTheDesk(Tier held, bool mayOpen)
    {
        await using var site = await AccessSite.StartAsync();

        var result = await site.Services.GetRequiredService<IAuthorizationService>()
            .AuthorizeAsync(Holding(held), HubEndpoints.OpenPolicyOf(HubApps.Desk));

        Assert.Equal(mayOpen, result.Succeeded);
    }

    [Fact]
    public async Task WithNoDeskPermissionTheCompanyRegistersNoOpenPolicy()
    {
        await using var site = await AccessSite.StartAsync(options => options.DeskPermission = null);

        var policy = await site.Services.GetRequiredService<IAuthorizationPolicyProvider>().GetPolicyAsync(HubEndpoints.OpenPolicyOf(HubApps.Desk));

        Assert.Null(policy);
    }

    private static ClaimsPrincipal Holding(Tier tier)
        => new(new ClaimsIdentity([new Claim(ErpAccessClaims.PermissionClaimType, TierAccess.KeyOf(tier))], ErpAccessClaims.IdentityType));
}
