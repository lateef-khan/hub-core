using HubCore.Chatwoot.Models;
using HubCore.TestKit;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>
/// The Public API at the wire, which sends no token. The replies are the ones a live Chatwoot sent,
/// kept in <c>Payloads</c>.
/// </summary>
public sealed class PublicClientTests
{
    [Fact]
    public async Task TheInboxIsReadWithItsWorkingHours()
    {
        var wire = new ReplayingHandler("inbox_hours") { Folder = "Chatwoot" };

        var inbox = await Client(wire).Public.Inboxes.GetAsync("inbox-key", Cancel);

        Assert.Equal(("America/Chicago", true, 7), (inbox.Timezone, inbox.WorkingHoursEnabled, inbox.WorkingHours.Count));
        var sunday = inbox.WorkingHours[0];
        Assert.Equal((0, true, false, (int?)null), (sunday.DayOfWeek, sunday.ClosedAllDay, sunday.OpenAllDay, sunday.OpenHour));
        var monday = inbox.WorkingHours[1];
        Assert.Equal((1, 9, 0, 17, 0), (monday.DayOfWeek, monday.OpenHour, monday.OpenMinutes, monday.CloseHour, monday.CloseMinutes));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Public}/inboxes/inbox-key", (string?)null), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task TheContactIsReadAsItself()
    {
        var wire = new ReplayingHandler("visitor_contact") { Folder = "Chatwoot" };

        var contact = await Client(wire).Public.Contacts.GetAsync("inbox-key", "probe-visitor-key-1", Cancel);

        Assert.Equal((20, "probe-visitor-key-1", null, "+13125550100"), (contact.Id, contact.SourceId, contact.Email, contact.PhoneNumber));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Public}/inboxes/inbox-key/contacts/probe-visitor-key-1", (string?)null), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task APageOfMessagesIsReadWithEachSendersKindAndNames()
    {
        var wire = new ReplayingHandler("visitor_messages") { Folder = "Chatwoot" };

        var messages = await Client(wire).Public.Messages.ListAsync("inbox-key", "probe-visitor-key-1", 18, cancellationToken: Cancel);

        Assert.Equal(
            [
                (95, MessageType.Incoming, "contact", "Probe Visitor", (string?)null),
                (96, MessageType.Outgoing, "agent_bot", "Hub AI", null),
                (98, MessageType.Outgoing, "user", "Matthew Hsu", "Matthew Hsu"),
            ],
            messages.Select(m => (m.Id, m.MessageType, m.Sender!.Type, m.Sender.Name, m.Sender.AvailableName)));
        Assert.Equal("Sorry to hear that. **Which model** is it?", messages[1].Content);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(
            ("GET", $"{Public}/inboxes/inbox-key/contacts/probe-visitor-key-1/conversations/18/messages", (string?)null),
            (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task AnOlderPageIsAskedForWithBefore()
    {
        var wire = new ReplayingHandler("visitor_messages") { Folder = "Chatwoot" };

        await Client(wire).Public.Messages.ListAsync("inbox-key", "probe-visitor-key-1", 18, before: 96, Cancel);

        Assert.EndsWith("/conversations/18/messages?before=96", Assert.Single(wire.Requests).Url);
    }

    // catchup_unknown_stamp holds messages stamped "phone", "sms", and none: the SDK hands each one's
    // content_attributes over as Chatwoot stored them.
    [Fact]
    public async Task ContentAttributesAreReadAsChatwootStoredThem()
    {
        var wire = new ReplayingHandler("catchup_unknown_stamp") { Folder = "Chatwoot" };

        var messages = await Client(wire).Public.Messages.ListAsync("inbox-key", "probe-visitor-key-1", 2, cancellationToken: Cancel);

        Assert.Equal(
            ["phone", null, "sms", "phone", "phone", null],
            messages.Select(m => (string?)m.ContentAttributes?["channel"]));
    }
}
