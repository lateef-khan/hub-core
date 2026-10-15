using HubCore.Desk;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

/// <summary>Reading staff's private notes back. <c>phone_conversation_messages</c> is a live Chatwoot's page: one private note.</summary>
public sealed class DeskNotesTests
{
    [Fact]
    public async Task TheNewestPrivateNoteWithTheHeadingIsFoundAsTheServiceUser()
    {
        var wire = Replay("phone_conversation_messages");

        var note = await new DeskNotes(Client(wire, ServiceToken)).FindNewestAsync(31, "📞 probe", Cancel);

        Assert.Equal("📞 probe\nPhone call 84dcee04-ba4d-33c5-b00b-c0e57599fa69", note);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(($"{Account}/conversations/31/messages", ServiceToken), (request.Url, request.Token));
    }

    [Fact]
    public async Task ANoteWithAnotherHeadingIsNotFound()
    {
        Assert.Null(await new DeskNotes(Client(Replay("phone_conversation_messages"))).FindNewestAsync(31, "Callback", Cancel));
    }
}
