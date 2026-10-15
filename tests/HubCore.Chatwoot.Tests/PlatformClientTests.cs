using HubCore.Chatwoot.Models;
using HubCore.TestKit;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>
/// The Platform API at the wire. The replies are the ones a live Chatwoot sent, kept in <c>Payloads</c>.
/// </summary>
public sealed class PlatformClientTests
{
    [Fact]
    public async Task AUserIsCreatedWithThePlatformToken()
    {
        var wire = new ReplayingHandler("platform_user_created") { Folder = "Chatwoot" };

        var user = await Client(wire).Platform.Users.CreateAsync(
            new() { Name = "Lateef Khan", Email = "lateef.khan@example.test", Password = "Secret-Pass-1!" }, Cancel);

        Assert.Equal((4, "Lateef Khan", "lateef.khan@example.test"), (user.Id, user.Name, user.Email));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Platform}/users", PlatformToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"name":"Lateef Khan","email":"lateef.khan@example.test","password":"Secret-Pass-1!"}""", request.Body);
    }

    [Fact]
    public async Task LoginReadsTheSignInLink()
    {
        var wire = new ReplayingHandler("sso_link") { Folder = "Chatwoot" };

        var link = await Client(wire).Platform.Users.LoginAsync(4, Cancel);

        Assert.Equal("http://desk.example.test:53000/app/login?email=lateef.khan%40example.test&sso_auth_token=REDACTED", link.Url);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Platform}/users/4/login", PlatformToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task AUserJoinsTheOptionsAccountWithARole()
    {
        var wire = new ReplayingHandler("account_user_created") { Folder = "Chatwoot" };

        var member = await Client(wire).Platform.AccountUsers.CreateAsync(new() { UserId = 4, Role = AccountRole.Agent }, Cancel);

        Assert.Equal((4, 1, 4, AccountRole.Agent), (member.Id, member.AccountId, member.UserId, member.Role));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Platform}/accounts/2/account_users", PlatformToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"user_id":4,"role":"agent"}""", request.Body);
    }

    [Fact]
    public async Task AUserLeavesTheAccountByADeleteWithABody()
    {
        var wire = new ReplayingHandler(payload: null) { Folder = "Chatwoot" };

        await Client(wire).Platform.AccountUsers.DeleteAsync(new() { UserId = 7 }, Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("DELETE", $"{Platform}/accounts/2/account_users", PlatformToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"user_id":7}""", request.Body);
    }

    // The token comes from the Platform API for a user the Platform App made; the reply has the token and the user.
    [Fact]
    public async Task ATokenIsAskedForWithThePlatformToken()
    {
        var wire = new ReplayingHandler("user_token") { Folder = "Chatwoot" };

        var token = await Client(wire).Platform.Users.TokenAsync(4, Cancel);

        Assert.Equal("user-4-token", token.AccessToken);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Platform}/users/4/token", PlatformToken), (request.Method, request.Url, request.Token));
    }
}
