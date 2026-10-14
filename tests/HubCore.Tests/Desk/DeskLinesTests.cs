using HubCore.Desk;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

/// <summary>What the bot posts into a Desk thread. The reply is the message a live Chatwoot created.</summary>
public sealed class DeskLinesTests
{
    private const string CallSource = "call:84dcee04-ba4d-33c5-b00b-c0e57599fa69";

    [Fact]
    public async Task AnAgentLineIsPostedAsOutgoingWithTheWebStamp()
    {
        var wire = Replay("message_created");

        await new DeskLines(Client(wire)).PostLineAsync(18, "Which model is it?", fromVisitor: false, DeskChannel.Web, Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/18/messages", BotToken), (request.Method, request.Url, request.Token));
        AssertJson(
            """{"content":"Which model is it?","message_type":"outgoing","private":false,"content_attributes":{"channel":"web"}}""",
            request.Body);
    }

    [Fact]
    public async Task APhoneCallersLineIsPostedAsIncomingWithThePhoneStamp()
    {
        var wire = Replay("message_created");

        await new DeskLines(Client(wire)).PostLineAsync(18, "Tuesday works.", fromVisitor: true, DeskChannel.Phone, Cancel);

        AssertJson(
            """{"content":"Tuesday works.","message_type":"incoming","private":false,"content_attributes":{"channel":"phone"}}""",
            Assert.Single(wire.Requests).Body);
    }

    [Fact]
    public async Task ANoteIsPostedPrivatelyAsTheBotWithItsSourceIdAndNoStamp()
    {
        var wire = Replay("message_created");

        await new DeskLines(Client(wire)).PostNoteAsync(31, "probe note", CallSource, Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/31/messages", BotToken), (request.Method, request.Url, request.Token));
        AssertJson(
            $$"""{"content":"probe note","message_type":"outgoing","private":true,"source_id":"{{CallSource}}"}""",
            request.Body);
    }

    [Fact]
    public async Task ANoteWithNoSourceIdCarriesNone()
    {
        var wire = Replay("message_created");

        await new DeskLines(Client(wire)).PostNoteAsync(31, "probe note", sourceId: null, Cancel);

        AssertJson("""{"content":"probe note","message_type":"outgoing","private":true}""", Assert.Single(wire.Requests).Body);
    }
}
