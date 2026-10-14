using System.Net;

using HubCore.Chatwoot;
using HubCore.Desk;
using HubCore.TestKit;

using Microsoft.Extensions.Options;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

/// <summary>
/// A Visitor's conversation as the Visitor sees it. The replies are the ones a live Chatwoot sent, kept in
/// <c>Payloads</c>.
/// </summary>
public sealed class VisitorMessagesTests
{
    [Fact]
    public async Task APageOfMessagesIsReadAsTheVisitorOldestFirst()
    {
        var wire = Replay("visitor_messages");

        var messages = await In(wire).ListAsync("probe-visitor-key-1", 18, before: null, Cancel);

        Assert.Equal(
            [
                new DeskMessage(95, "My treadmill belt slips.", DeskSender.Visitor, "Probe Visitor", DeskChannel.Web),
                new DeskMessage(96, "Sorry to hear that. **Which model** is it?", DeskSender.Bot, "Hub AI", DeskChannel.Web),
                new DeskMessage(98, "Hi, this is Matthew from support.", DeskSender.Staff, "Matthew", DeskChannel.Web),
            ],
            messages);

        var request = Assert.Single(wire.Requests);
        Assert.Equal("http://chatwoot.test/public/api/v1/inboxes/inbox-key/contacts/probe-visitor-key-1/conversations/18/messages", request.Url);
        Assert.Null(request.Token);
    }

    [Fact]
    public async Task AnOlderPageIsAskedForWithBefore()
    {
        var wire = Replay("visitor_messages");

        await In(wire).ListAsync("probe-visitor-key-1", 18, before: 96, Cancel);

        Assert.EndsWith("/conversations/18/messages?before=96", Assert.Single(wire.Requests).Url, StringComparison.Ordinal);
    }

    // catchup_unknown_stamp is local Chatwoot's catchup_phone page with 143's stamp changed to "sms", a channel this
    // Hub does not have: it reads as the web chat's, as a message with no stamp does.
    [Fact]
    public async Task EachMessageReadsItsChannelStampAndAStampNoChannelHasReadsAsTheWebChats()
    {
        var messages = await In(Replay("catchup_unknown_stamp")).ListAsync("probe-visitor-key-1", 2, before: null, Cancel);

        Assert.Equal(
            [DeskChannel.Phone, DeskChannel.Web, DeskChannel.Web, DeskChannel.Phone, DeskChannel.Phone, DeskChannel.Web],
            messages!.Select(m => m.Channel));
    }

    [Fact]
    public async Task AConversationThatIsNotTheVisitorsHasNoMessages()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.NotFound) { Folder = "Desk" };

        Assert.Null(await In(wire).ListAsync("probe-visitor-key-2", 18, before: null, Cancel));
    }

    [Fact]
    public async Task AnyOtherRefusalIsNotMistakenForSomeoneElsesChat()
    {
        var wire = new ReplayingHandler(payload: null, HttpStatusCode.InternalServerError) { Folder = "Desk" };

        await Assert.ThrowsAsync<ChatwootApiException>(
            () => In(wire).ListAsync("probe-visitor-key-1", 18, before: null, Cancel));
    }

    private static VisitorMessages In(HttpMessageHandler wire)
        => new(Client(wire), Options.Create(new DeskOptions { InboxIdentifier = Inbox }));
}
