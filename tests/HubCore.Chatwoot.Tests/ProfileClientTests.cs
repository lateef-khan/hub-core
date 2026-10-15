using System.Text.Json.Nodes;

using HubCore.Chatwoot.Models;
using HubCore.TestKit;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>
/// A user's own settings at the wire, as the user: the profile and the notification settings. The replies are shaped
/// after the views of Chatwoot 4.18 (<c>profile</c>, <c>notification_settings</c>).
/// </summary>
public sealed class ProfileClientTests
{
    private const string Profile = "http://chatwoot.test/api/v1/profile";

    [Fact]
    public async Task TheProfileCarriesTheDashboardSettingsTheUserHas()
    {
        var wire = new ReplayingHandler("profile") { Folder = "Chatwoot" };

        var profile = await Client(wire).Profile.GetAsync(Cancel);

        Assert.Equal(4, profile.Id);
        Assert.Equal("ding", (string?)profile.UiSettings!["notification_tone"]);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", Profile, ApiToken), (request.Method, request.Url, request.Token));
    }

    // Chatwoot replaces the whole object, so the request carries it whole, inside "profile".
    [Fact]
    public async Task TheDashboardSettingsAreSentWholeInsideTheProfile()
    {
        var wire = new ReplayingHandler("profile") { Folder = "Chatwoot" };

        await Client(wire).Profile.UpdateAsync(
            new UpdateProfileRequest { UiSettings = new JsonObject { ["notification_tone"] = "ding", ["enable_audio_alerts"] = "unassigned" } },
            Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("PUT", Profile, ApiToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"profile":{"ui_settings":{"notification_tone":"ding","enable_audio_alerts":"unassigned"}}}""", request.Body);
    }

    [Fact]
    public async Task TheNotificationSettingsListTheFlagsTheUserHasOn()
    {
        var wire = new ReplayingHandler("notification_settings") { Folder = "Chatwoot" };

        var settings = await Client(wire).NotificationSettings.GetAsync(Cancel);

        Assert.Equal(["email_conversation_assignment"], settings.SelectedEmailFlags);
        Assert.Equal(["push_conversation_assignment"], settings.SelectedPushFlags);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/notification_settings", ApiToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task BothFlagListsAreSentWholeInsideTheNotificationSettings()
    {
        var wire = new ReplayingHandler("notification_settings") { Folder = "Chatwoot" };

        await Client(wire).NotificationSettings.UpdateAsync(
            new UpdateNotificationSettingsRequest
            {
                SelectedEmailFlags = ["email_conversation_assignment"],
                SelectedPushFlags = ["push_conversation_assignment", "push_conversation_creation"],
            },
            Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("PATCH", $"{Account}/notification_settings", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson(
            """
            {"notification_settings":{
              "selected_email_flags":["email_conversation_assignment"],
              "selected_push_flags":["push_conversation_assignment","push_conversation_creation"]}}
            """,
            request.Body);
    }

    [Fact]
    public async Task ACallAsAnotherUserSendsThatUsersTokenThroughTheSameWire()
    {
        var wire = new ReplayingHandler("profile") { Folder = "Chatwoot" };

        await Client(wire).ActingAs("user-4-token").Profile.GetAsync(Cancel);

        Assert.Equal("user-4-token", Assert.Single(wire.Requests).Token);
    }
}
