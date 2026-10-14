using HubCore.Chatwoot.Models;
using HubCore.TestKit;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>
/// Messages at the wire. The replies are the ones a live Chatwoot sent, kept in <c>Payloads</c>;
/// <c>message_created</c> is the note from <c>message_search_found</c>, the one the bot posted.
/// </summary>
public sealed class MessagesClientTests
{
    private const string CallSource = "phone:84dcee04-ba4d-33c5-b00b-c0e57599fa69";

    [Fact]
    public async Task ListReadsEachMessageWithItsSender()
    {
        var wire = new ReplayingHandler("phone_conversation_messages") { Folder = "Chatwoot" };

        var messages = await Client(wire).Messages.ListAsync(31, cancellationToken: Cancel);

        var note = Assert.Single(messages);
        Assert.Equal((1, MessageType.Outgoing, true, CallSource), (note.Id, note.MessageType, note.Private, note.SourceId));
        Assert.Equal("📞 probe\nPhone call 84dcee04-ba4d-33c5-b00b-c0e57599fa69", note.Content);
        Assert.Equal((31, 1), (note.ConversationId, note.InboxId));
        Assert.Equal(DateTimeOffset.FromUnixTimeSeconds(1790836303), note.CreatedAt);
        Assert.Equal((1, "agent_bot", "Hub AI"), (note.Sender!.Id, note.Sender.Type, note.Sender.Name));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/conversations/31/messages", ApiToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task AnOlderPageIsAskedForWithBefore()
    {
        var wire = new ReplayingHandler("phone_conversation_messages") { Folder = "Chatwoot" };

        await Client(wire).Messages.ListAsync(31, before: 96, Cancel);

        Assert.Equal($"{Account}/conversations/31/messages?before=96", Assert.Single(wire.Requests).Url);
    }

    [Fact]
    public async Task CreateSendsAPrivateNoteWithItsSourceId()
    {
        var wire = new ReplayingHandler("message_created") { Folder = "Chatwoot" };

        var note = await Client(wire).Messages.CreateAsync(
            31,
            new() { Content = "📞 probe\nPhone call 84dcee04-ba4d-33c5-b00b-c0e57599fa69", Private = true, SourceId = CallSource },
            Cancel);

        Assert.Equal((1, true, CallSource), (note.Id, note.Private, note.SourceId));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/31/messages", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson(
            """{"content":"📞 probe\nPhone call 84dcee04-ba4d-33c5-b00b-c0e57599fa69","message_type":"outgoing","private":true,"source_id":"phone:84dcee04-ba4d-33c5-b00b-c0e57599fa69"}""",
            request.Body);
    }

    [Fact]
    public async Task CreateSendsTheMessageTypeAsAWordAndTheContentAttributesAsGiven()
    {
        var wire = new ReplayingHandler("message_created") { Folder = "Chatwoot" };

        await Client(wire).Messages.CreateAsync(
            2,
            new() { Content = "Tuesday works.", MessageType = MessageType.Incoming, ContentAttributes = new() { ["channel"] = "phone" } },
            Cancel);

        AssertJson(
            """{"content":"Tuesday works.","message_type":"incoming","private":false,"content_attributes":{"channel":"phone"}}""",
            Assert.Single(wire.Requests).Body);
    }

    [Fact]
    public async Task SearchSendsTheQueryAndPageAndReadsTheMessages()
    {
        var wire = new ReplayingHandler("message_search_found") { Folder = "Chatwoot" };

        var found = await Client(wire).Messages.SearchAsync("84dcee04-ba4d-33c5-b00b-c0e57599fa69", cancellationToken: Cancel);

        Assert.Equal((1, (bool?)null, (int?)null), (found.Page, found.HasMore, found.TotalCount));
        var message = Assert.Single(found.Items);
        Assert.Equal((1, 1, 31), (message.Id, message.InboxId, message.ConversationId));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/search/messages?q=84dcee04-ba4d-33c5-b00b-c0e57599fa69&page=1", ApiToken), (request.Method, request.Url, request.Token));
    }
}
