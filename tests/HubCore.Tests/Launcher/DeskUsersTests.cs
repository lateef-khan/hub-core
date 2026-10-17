using System.Net;
using System.Text.Json.Nodes;

using HubCore.Desk;
using HubCore.TestKit;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Tests.Launcher.TestLauncher;

namespace HubCore.Tests.Launcher;

/// <summary>
/// Desk users as Desk linking wires them: each call made by the identity it needs, against replies a live
/// Chatwoot sent.
/// </summary>
public sealed class DeskUsersTests
{
    [Theory]
    [InlineData(1, true)]
    [InlineData(4, false)]
    public async Task AUserOnTheAgentListIsInTheAccountWhateverItsRole(int userId, bool expected)
    {
        var wire = Replay("agents");
        await using var host = Start(wire);

        Assert.Equal(expected, await host.Get<DeskUsers>().IsInAccountAsync(userId, Cancel));
        var request = Assert.Single(wire.Requests);
        Assert.Equal(($"{Account}/agents", AdminToken), (request.Url, request.Token));
    }

    [Fact]
    public async Task ANewUserIsMadeWithThePlatformTokenAndNoEmailIsAsked()
    {
        var wire = Replay("platform_user_created");
        await using var host = Start(wire);

        var id = await host.Get<DeskUsers>().CreateUserAsync("Lateef Khan", "lateef.khan@example.test", Cancel);

        Assert.Equal(4, id);
        var request = Assert.Single(wire.Requests);
        Assert.Equal(($"{Platform}/users", PlatformToken), (request.Url, request.Token));
        var body = JsonNode.Parse(request.Body)!;
        Assert.Equal("Lateef Khan", (string?)body["name"]);
        Assert.Equal("lateef.khan@example.test", (string?)body["email"]);
        Assert.True(((string?)body["password"])!.Length >= 32);
    }

    [Fact]
    public async Task JoiningTheAccountAsksForTheAgentRole()
    {
        var wire = Replay("account_user_created");
        await using var host = Start(wire);

        await host.Get<DeskUsers>().JoinAccountAsync(7, Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(($"{Platform}/accounts/2/account_users", PlatformToken), (request.Url, request.Token));
        TestDesk.AssertJson("""{"user_id":7,"role":"agent"}""", request.Body);
    }

    [Fact]
    public async Task JoiningTheAccountTwiceAnswers200AndIsNotAnError()
    {
        var wire = new ReplayingHandler("account_user_again", HttpStatusCode.OK) { Folder = "Launcher" };
        await using var host = Start(wire);

        await host.Get<DeskUsers>().JoinAccountAsync(7, Cancel);

        Assert.Single(wire.Requests);
    }

    [Fact]
    public async Task JoiningTheInboxAddsTheMemberToTheChatInboxAndThePhoneInboxWithTheAdminToken()
    {
        var wire = Replay("inbox_members", "inbox_members");
        await using var host = Start(wire);

        await host.Get<DeskUsers>().JoinInboxAsync(7, Cancel);

        Assert.Equal(2, wire.Requests.Count);
        Assert.All(wire.Requests, request => Assert.Equal(("POST", $"{Account}/inbox_members", AdminToken), (request.Method, request.Url, request.Token)));
        TestDesk.AssertJson("""{"inbox_id":1,"user_ids":[7]}""", wire.Requests[0].Body);
        TestDesk.AssertJson("""{"inbox_id":3,"user_ids":[7]}""", wire.Requests[1].Body);
    }

    // A host with no Phone inbox has nothing to join.
    [Fact]
    public async Task WithNoPhoneInboxOnlyTheChatInboxIsJoined()
    {
        var wire = Replay("inbox_members");
        await using var host = TestDeskHost.Start(
            wire, hub => hub.AddDeskLinking(), settings: Settings(new Dictionary<string, string?> { ["Desk:PhoneInboxId"] = null }));

        await host.Get<DeskUsers>().JoinInboxAsync(7, Cancel);

        TestDesk.AssertJson("""{"inbox_id":1,"user_ids":[7]}""", Assert.Single(wire.Requests).Body);
    }

    [Fact]
    public async Task TheSignInLinkIsTheUrlChatwootGivesAskedForWithThePlatformToken()
    {
        var wire = Replay("sso_link");
        await using var host = Start(wire);

        var link = await host.Get<DeskUsers>().SignInLinkAsync(7, Cancel);

        Assert.Equal(
            "http://desk.example.test:53000/app/login?email=lateef.khan%40example.test&sso_auth_token=REDACTED",
            link.OriginalString);
        var request = Assert.Single(wire.Requests);
        Assert.Equal(($"{Platform}/users/7/login", PlatformToken), (request.Url, request.Token));
    }

    private static TestDeskHost Start(HttpMessageHandler wire)
        => TestDeskHost.Start(wire, hub => hub.AddDeskLinking(), settings: Settings());
}
