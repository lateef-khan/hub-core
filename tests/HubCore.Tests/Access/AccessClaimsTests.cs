using System.Security.Claims;

using HubCore.Access;

using Microsoft.AspNetCore.Authentication;
using Microsoft.Extensions.Caching.Hybrid;
using Microsoft.Extensions.DependencyInjection;

using Xunit;

namespace HubCore.Tests.Access;

/// <summary>What <c>AddErpAccess</c> puts on a signed-in Person as claims, and how long it trusts the ERP's answer.</summary>
public sealed class AccessClaimsTests
{
    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    [Fact]
    public async Task ThePersonsPermissionsBecomeTheCallersPermissions()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, "Role-Bronze", "Billing Team");

        var user = await TransformAsync(site, SignedIn(person));

        Assert.Equal([Tier.Bronze, Tier.Billing], ErpAccessClaims.PermissionsOf<Tier>(user).Order());
        Assert.False(ErpAccessClaims.IsBanned(user));
    }

    [Fact]
    public async Task APermissionClaimCarriesTheNamedKeyWhenTheMemberHasOneAndTheMemberNameOtherwise()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, "Role-Silver", "Billing Team");

        var user = await TransformAsync(site, SignedIn(person));

        var keys = user.Identities
            .Single(identity => identity.AuthenticationType == ErpAccessClaims.IdentityType)
            .FindAll(ErpAccessClaims.PermissionClaimType)
            .Select(claim => claim.Value);
        Assert.Equal(["Billing", "tier.silver"], keys.Order(StringComparer.Ordinal));
        Assert.Equal([Tier.Silver, Tier.Billing], ErpAccessClaims.PermissionsOf<Tier>(user).Order());
    }

    [Fact]
    public async Task ABannedPersonGetsTheBannedClaimAndNoPermission()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Off", enabled: false, "Role-Gold");

        var user = await TransformAsync(site, SignedIn(person));

        Assert.True(ErpAccessClaims.IsBanned(user));
        Assert.Empty(ErpAccessClaims.PermissionsOf<Tier>(user));
    }

    [Fact]
    public async Task TransformingTwiceAddsTheIdentityOnce()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, "Role-Gold");
        var user = SignedIn(person);

        await TransformAsync(site, user);
        await TransformAsync(site, user);

        Assert.Single(user.Identities, identity => identity.AuthenticationType == ErpAccessClaims.IdentityType);
    }

    [Fact]
    public async Task AChangeInTheErpShowsOnlyOnceTheCachedAccessExpiresOrIsRemoved()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, "Role-Silver");
        await TransformAsync(site, SignedIn(person));

        site.Erp.Users[0] = site.Erp.Users[0] with { Roles = ["Role-Gold"] };
        var cached = await TransformAsync(site, SignedIn(person));

        await site.Services.GetRequiredService<HybridCache>().RemoveAsync(ErpAccessCache.KeyOf(person), Cancel);
        var fresh = await TransformAsync(site, SignedIn(person));

        Assert.Equal([Tier.Silver], ErpAccessClaims.PermissionsOf<Tier>(cached));
        Assert.Equal([Tier.Gold], ErpAccessClaims.PermissionsOf<Tier>(fresh));
    }

    [Fact]
    public async Task EveryCachedAccessCanBeDroppedAtOnceByItsTag()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, "Role-Silver");
        await TransformAsync(site, SignedIn(person));
        site.Erp.Users[0] = site.Erp.Users[0] with { Roles = ["Role-Gold"] };

        await site.Services.GetRequiredService<HybridCache>().RemoveByTagAsync(ErpAccessCache.Tag, Cancel);
        var fresh = await TransformAsync(site, SignedIn(person));

        Assert.Equal([Tier.Gold], ErpAccessClaims.PermissionsOf<Tier>(fresh));
    }

    [Fact]
    public async Task ASubjectThatIsNotAPersonIdGetsNothingAndAsksTheErpNothing()
    {
        await using var site = await AccessSite.StartAsync();
        var user = new ClaimsPrincipal(new ClaimsIdentity([new Claim(ClaimTypes.NameIdentifier, "user_123")], "erp"));

        user = await TransformAsync(site, user);

        Assert.Empty(ErpAccessClaims.PermissionsOf<Tier>(user));
        Assert.Empty(site.Erp.UserCalls);
    }

    [Fact]
    public void OnlyTheAccessIdentitysClaimsCountAndAKeyTheCodeDoesNotHaveOrANumberIsIgnored()
    {
        var user = new ClaimsPrincipal(new ClaimsIdentity([new Claim(ErpAccessClaims.PermissionClaimType, "Gold")], "erp"));
        user.AddIdentity(new ClaimsIdentity(
            [
                new Claim(ErpAccessClaims.PermissionClaimType, "Billing"),
                new Claim(ErpAccessClaims.PermissionClaimType, "tier.silver"),
                new Claim(ErpAccessClaims.PermissionClaimType, "Silver"),
                new Claim(ErpAccessClaims.PermissionClaimType, "Platinum"),
                new Claim(ErpAccessClaims.PermissionClaimType, "1"),
            ],
            ErpAccessClaims.IdentityType));

        Assert.Equal([Tier.Silver, Tier.Billing], ErpAccessClaims.PermissionsOf<Tier>(user).Order());
        Assert.Empty(ErpAccessClaims.PermissionsOf<Tier>(null));
    }

    private static ClaimsPrincipal SignedIn(Guid person)
        => new(new ClaimsIdentity([new Claim(ClaimTypes.NameIdentifier, person.ToString())], "erp"));

    private static Task<ClaimsPrincipal> TransformAsync(AccessSite site, ClaimsPrincipal user)
        => site.Services.GetRequiredService<IClaimsTransformation>().TransformAsync(user);
}
