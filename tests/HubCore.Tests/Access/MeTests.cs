using System.Net;
using System.Net.Http.Json;

using HubCore.Access;

using Xunit;

namespace HubCore.Tests.Access;

/// <summary><c>GET /v1/me</c>: who the Caller is and what they hold, and the one route a banned Person still reaches.</summary>
public sealed class MeTests
{
    private static CancellationToken Cancel => TestContext.Current.CancellationToken;

    [Fact]
    public async Task ASignedInPersonIsKnownByTheirErpNameEmailAndPermissionsAndTheAgentTheyGet()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Ann Lee", enabled: true, "Role-Silver", "Billing Team", "Sales User");
        await site.SignInAsync(person);

        var response = await site.Browser.GetAsync(HubRoutes.MePattern, navigate: false);
        var me = await response.Content.ReadFromJsonAsync<Me>(Cancel);

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal((person, "Ann Lee", $"{person:N}@example.test", false, "tier.silver"), (me!.Id, me.Name, me.Email, me.Banned, me.Agent));
        Assert.Equal(["tier.silver", "Billing"], me.Permissions);
    }

    [Fact]
    public async Task APersonWithNoAgentPermissionGetsNoAgent()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Bo", enabled: true, "Billing Team");
        await site.SignInAsync(person);

        var me = await (await site.Browser.GetAsync(HubRoutes.MePattern, navigate: false)).Content.ReadFromJsonAsync<Me>(Cancel);

        Assert.Equal(["Billing"], me!.Permissions);
        Assert.Null(me.Agent);
    }

    [Fact]
    public async Task ABannedPersonIsBannedOnMeAndRefusedOnEveryOtherRoute()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Off", enabled: false, "Role-Gold");
        await site.SignInAsync(person);

        var me = await site.Browser.GetAsync(HubRoutes.MePattern, navigate: false);
        var ping = await site.Browser.GetAsync("/v1/ping", navigate: false);

        var body = await me.Content.ReadFromJsonAsync<Me>(Cancel);
        Assert.True(body!.Banned);
        Assert.Empty(body.Permissions);
        Assert.Null(body.Agent);
        Assert.Equal([HttpStatusCode.OK, HttpStatusCode.Unauthorized], [me.StatusCode, ping.StatusCode]);
    }

    [Fact]
    public async Task APersonTheErpNoLongerHasIsBannedOnMeNotSignedOut()
    {
        var person = Guid.NewGuid();
        await using var site = await AccessSite.StartAsync();
        site.AddUser(person, "Gone", enabled: true, "Role-Gold");
        await site.SignInAsync(person);
        site.Erp.Users.Clear();

        var me = await site.Browser.GetAsync(HubRoutes.MePattern, navigate: false);

        var body = await me.Content.ReadFromJsonAsync<Me>(Cancel);
        Assert.Equal(HttpStatusCode.OK, me.StatusCode);
        Assert.Equal((person, string.Empty, string.Empty, true, null), (body!.Id, body.Name, body.Email, body.Banned, body.Agent));
        Assert.Empty(body.Permissions);
    }

    [Fact]
    public async Task ASignedOutFetchGets401OnMe()
    {
        await using var site = await AccessSite.StartAsync();

        var response = await site.Browser.GetAsync(HubRoutes.MePattern, navigate: false);

        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
    }
}
