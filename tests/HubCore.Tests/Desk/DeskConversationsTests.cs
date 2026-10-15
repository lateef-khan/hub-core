using HubCore.Desk;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

/// <summary>
/// The conversation as the bot reads it, and handing it to staff. <c>conversation_shown</c> and
/// <c>conversation_shown_open</c> are a live Chatwoot's: conversation 18 is pending, conversation 20 is open.
/// </summary>
public sealed class DeskConversationsTests
{
    [Fact]
    public async Task TheBotReadsAConversationsIdsAndStatusAndThePendingOneIsTheAgents()
    {
        var wire = Replay("conversation_shown");

        var conversation = await new DeskConversations(Client(wire)).GetAsync(18, Cancel);

        Assert.Equal((18, Guid.Parse("e86f9a8c-9b8c-4b84-9c3b-16b72acdbea1"), 20), (conversation.Id, conversation.Uuid, conversation.Meta!.Sender!.Id));
        Assert.True(DeskConversations.AgentHolds(conversation));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(($"{Account}/conversations/18", BotToken), (request.Url, request.Token));
    }

    [Fact]
    public async Task AnOpenConversationIsAPersonsNotTheAgents()
    {
        var conversation = await new DeskConversations(Client(Replay("conversation_shown_open"))).GetAsync(20, Cancel);

        Assert.False(DeskConversations.AgentHolds(conversation));
    }

    [Fact]
    public async Task HandingAConversationToStaffOpensItAsTheBot()
    {
        var wire = Replay("phone_conversation_resolved");

        await new DeskConversations(Client(wire)).HandToStaffAsync(18, Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/18/toggle_status", BotToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"status":"open"}""", request.Body);
    }

    [Fact]
    public async Task TheBotGivesAConversationToATeam()
    {
        var wire = Replay((string?)null);

        await new DeskConversations(Client(wire)).AssignTeamAsync(18, 2, Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/18/assignments", BotToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"team_id":2}""", request.Body);
    }

    [Fact]
    public async Task TheContactOfAConversationIsTheOneItIsWith()
    {
        var conversation = await new DeskConversations(Client(Replay("conversation_shown"))).GetAsync(18, Cancel);

        Assert.Equal(20, DeskConversations.ContactOf(conversation));
    }
}
