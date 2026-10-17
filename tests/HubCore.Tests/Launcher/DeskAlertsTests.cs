using System.Net;

using HubCore.Desk;
using HubCore.Launcher;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using Xunit;

using static HubCore.Tests.Launcher.TestLauncher;

namespace HubCore.Tests.Launcher;

/// <summary>
/// The handoff alerts of a Desk user. The replies are shaped after the views of Chatwoot 4.18 (<c>users/token</c>,
/// <c>profile</c>, <c>notification_settings</c>): user 4 starts with Chatwoot's default, push for an assignment only, and
/// has a dashboard setting of their own, which must stay. The user's own calls carry the token the Platform App gave.
/// </summary>
public sealed class DeskAlertsTests
{
    private const string UserToken = "user-4-token";

    [Fact]
    public async Task ANewUserGetsPushForANewConversationAMentionAndAnAssignmentAndASoundForTheUnassignedAndKeepsTheirOwnSettings()
    {
        var wire = Replay("user_token", "profile_new_user", "notification_settings_default", "notification_settings_updated", "profile_new_user");
        await using var host = Start(wire);

        Assert.True(await host.Get<DeskAlerts>().TurnOnAsync(4, Cancel));

        Assert.Equal(
            [
                ("POST", $"{Platform}/users/4/token", PlatformToken),
                ("GET", "http://chatwoot.test/api/v1/profile", UserToken),
                ("GET", $"{Account}/notification_settings", UserToken),
                ("PATCH", $"{Account}/notification_settings", UserToken),
                ("PUT", "http://chatwoot.test/api/v1/profile", UserToken),
            ],
            wire.Requests.Select(r => (r.Method, r.Url, r.Token)));

        // The email flags and the push flag the user had are sent back with the new ones.
        TestDesk.AssertJson(
            """
            {"notification_settings":{
              "selected_email_flags":["email_conversation_assignment"],
              "selected_push_flags":["push_conversation_assignment","push_conversation_creation","push_conversation_mention"]}}
            """,
            wire.Requests[3].Body);

        // The setting Chatwoot replaces whole is sent back with the user's own keys.
        TestDesk.AssertJson(
            """
            {"profile":{"ui_settings":{
              "is_contact_sidebar_open":false,
              "notification_tone":"ding",
              "enable_audio_alerts":"unassigned",
              "hub_alerts_applied":true}}}
            """,
            wire.Requests[4].Body);
    }

    // A user who turned it all off after the Hub turned it on has decided; the Hub does not turn it on again.
    [Fact]
    public async Task AUserTheHubDidThisForBeforeIsLeftAlone()
    {
        var wire = Replay("user_token", "profile_alerts_applied");
        await using var host = Start(wire);

        Assert.False(await host.Get<DeskAlerts>().TurnOnAsync(4, Cancel));

        Assert.Equal(["POST", "GET"], wire.Requests.Select(r => r.Method));
    }

    [Fact]
    public async Task WhatIsAlreadyOnIsNotSentAgainAndASoundForEveryConversationStays()
    {
        var wire = Replay("user_token", "profile_alerts_all_on", "notification_settings_all_on", "profile_alerts_all_on");
        await using var host = Start(wire);

        Assert.True(await host.Get<DeskAlerts>().TurnOnAsync(4, Cancel));

        Assert.Equal(["POST", "GET", "GET", "PUT"], wire.Requests.Select(r => r.Method));
        TestDesk.AssertJson(
            """{"profile":{"ui_settings":{"enable_audio_alerts":"all","always_play_audio_alert":true,"hub_alerts_applied":true}}}""",
            wire.Requests[3].Body);
    }

    // The dashboard writes the kinds of conversation joined by +, and none for no sound.
    [Theory]
    [InlineData(null, "unassigned")]
    [InlineData("", "unassigned")]
    [InlineData("none", "unassigned")]
    [InlineData("assigned", "assigned+unassigned")]
    [InlineData("assigned+notme", "assigned+notme+unassigned")]
    [InlineData("none+assigned", "assigned+unassigned")]
    [InlineData("unassigned+notme", "unassigned+notme")]
    [InlineData("all", "all")]
    public void TheSoundForTheUnassignedIsAddedToWhatTheUserChose(string? current, string expected)
        => Assert.Equal(expected, DeskAlerts.AudioWith(current));

    // The Platform App can ask for the token only of a user it made; a refusal must not stop a sign-in.
    [Theory]
    [InlineData(HttpStatusCode.Unauthorized)]
    [InlineData(HttpStatusCode.NotFound)]
    public async Task AUserThePlatformAppDidNotMakeIsSkippedWithoutAnError(HttpStatusCode status)
    {
        var wire = new ReplayingHandler(payload: null, status) { Folder = "Launcher" };
        await using var host = Start(wire);

        await host.Get<DeskAlerts>().TryTurnOnAsync(4, Cancel);

        Assert.Single(wire.Requests);
    }

    // A user linked while there was one inbox is in the Phone inbox only; the pass puts them in the Chat inbox too. User 1
    // is an administrator no Person holds, and user 3's link is not ready: neither is put in an inbox.
    [Fact]
    public async Task TheStartupPassAddsOnlyUsersWithAReadyDeskLinkToTheChatAndPhoneInboxesAndTurnsEveryMembersAlertsOn()
    {
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser("person-2", HubApps.Desk, "2", Ready: true), Cancel);
        await links.SaveAsync(new LinkedUser("person-3", HubApps.Desk, "3", Ready: false), Cancel);
        var wire = new ReplayingHandler(
            [
                ("agents", HttpStatusCode.OK),
                ("user_token", HttpStatusCode.OK),
                ("profile_alerts_applied", HttpStatusCode.OK),
                ("inbox_members", HttpStatusCode.OK),
                ("inbox_members", HttpStatusCode.OK),
                ("user_token", HttpStatusCode.OK),
                ("profile_alerts_applied", HttpStatusCode.OK),
                ("user_token", HttpStatusCode.OK),
                ("profile_alerts_applied", HttpStatusCode.OK),
            ])
        { Folder = "Launcher" };
        await using var host = Start(wire, links);

        await RunAsync(host.Get<IEnumerable<IHostedService>>().OfType<DeskAlertsBackfill>().Single());

        Assert.Equal(
            [
                ("GET", $"{Account}/agents", AdminToken),
                ("POST", $"{Platform}/users/1/token", PlatformToken),
                ("GET", "http://chatwoot.test/api/v1/profile", UserToken),
                ("POST", $"{Account}/inbox_members", AdminToken),
                ("POST", $"{Account}/inbox_members", AdminToken),
                ("POST", $"{Platform}/users/2/token", PlatformToken),
                ("GET", "http://chatwoot.test/api/v1/profile", UserToken),
                ("POST", $"{Platform}/users/3/token", PlatformToken),
                ("GET", "http://chatwoot.test/api/v1/profile", UserToken),
            ],
            wire.Requests.Select(r => (r.Method, r.Url, r.Token)));
        TestDesk.AssertJson("""{"inbox_id":1,"user_ids":[2]}""", wire.Requests[3].Body);
        TestDesk.AssertJson("""{"inbox_id":3,"user_ids":[2]}""", wire.Requests[4].Body);
    }

    [Fact]
    public async Task TheStartupPassGoesOnPastAUserChatwootRefuses()
    {
        var links = new InMemoryLinkedUserStore();
        await links.SaveAsync(new LinkedUser("person-2", HubApps.Desk, "2", Ready: true), Cancel);
        await links.SaveAsync(new LinkedUser("person-3", HubApps.Desk, "3", Ready: true), Cancel);
        var wire = new ReplayingHandler([("agents", HttpStatusCode.OK), (null, HttpStatusCode.Unauthorized)]) { Folder = "Launcher" };
        await using var host = Start(wire, links);

        await RunAsync(host.Get<IEnumerable<IHostedService>>().OfType<DeskAlertsBackfill>().Single());

        Assert.Equal(
            [
                ("GET", $"{Account}/agents", AdminToken),
                ("POST", $"{Platform}/users/1/token", PlatformToken),
                ("POST", $"{Account}/inbox_members", AdminToken),
                ("POST", $"{Platform}/users/2/token", PlatformToken),
                ("POST", $"{Account}/inbox_members", AdminToken),
                ("POST", $"{Platform}/users/3/token", PlatformToken),
            ],
            wire.Requests.Select(r => (r.Method, r.Url, r.Token)));
    }

    // The Desk can be down while the Hub starts; the start goes on.
    [Fact]
    public async Task TheStartupPassNeverStopsTheStart()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.Unauthorized) { Folder = "Launcher" };
        await using var host = Start(wire);

        await RunAsync(host.Get<IEnumerable<IHostedService>>().OfType<DeskAlertsBackfill>().Single());

        Assert.Single(wire.Requests);
    }

    private static async Task RunAsync(BackgroundService service)
    {
        await service.StartAsync(Cancel);
        await service.ExecuteTask!;
    }

    private static TestDeskHost Start(HttpMessageHandler wire, InMemoryLinkedUserStore? links = null)
        => TestDeskHost.Start(
            wire,
            hub =>
            {
                hub.AddDeskLinking();
                hub.Services.AddSingleton<ILinkedUserStore>(links ?? new InMemoryLinkedUserStore());
            },
            settings: Settings());
}
