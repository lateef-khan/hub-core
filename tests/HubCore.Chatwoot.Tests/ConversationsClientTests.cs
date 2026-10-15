using HubCore.Chatwoot.Models;
using HubCore.TestKit;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>
/// Conversations, their labels, and their assignments at the wire. The replies are the ones a live
/// Chatwoot sent, kept in <c>Payloads</c>.
/// </summary>
public sealed class ConversationsClientTests
{
    [Fact]
    public async Task GetReadsTheIdsStatusAndContact()
    {
        var wire = new ReplayingHandler("conversation_shown") { Folder = "Chatwoot" };

        var conversation = await Client(wire).Conversations.GetAsync(18, Cancel);

        Assert.Equal(18, conversation.Id);
        Assert.Equal(Guid.Parse("e86f9a8c-9b8c-4b84-9c3b-16b72acdbea1"), conversation.Uuid);
        Assert.Equal(ConversationStatus.Pending, conversation.Status);
        Assert.Equal(20, conversation.Meta!.Sender!.Id);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/conversations/18", ApiToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task CreateSendsTheContactAndInboxAndReadsTheConversation()
    {
        var wire = new ReplayingHandler("phone_conversation_created") { Folder = "Chatwoot" };

        var conversation = await Client(wire).Conversations.CreateAsync(
            new() { SourceId = "5f0c6c2e-0000-4000-8000-000000000007", InboxId = 1, ContactId = 7 }, Cancel);

        Assert.Equal((31, ConversationStatus.Pending), (conversation.Id, conversation.Status));
        Assert.Empty(conversation.Messages);
        Assert.Null(conversation.LastNonActivityMessage);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"source_id":"5f0c6c2e-0000-4000-8000-000000000007","inbox_id":1,"contact_id":7}""", request.Body);
    }

    [Fact]
    public async Task FilterSendsEveryConditionWithItsJoinAndReadsThePage()
    {
        var wire = new ReplayingHandler("conversations_waiting") { Folder = "Chatwoot" };

        var found = await Client(wire).Conversations.FilterAsync(
            new()
            {
                Payload =
                [
                    new() { AttributeKey = "callback_phone", FilterOperator = "equal_to", Values = ["+12015550123"], QueryOperator = "and" },
                    new() { AttributeKey = "labels", FilterOperator = "equal_to", Values = ["callback"] },
                ],
            },
            cancellationToken: Cancel);

        Assert.Equal((1, (bool?)null, (int?)1), (found.Page, found.HasMore, found.TotalCount));
        var conversation = Assert.Single(found.Items);
        Assert.Equal(1, conversation.Id);
        Assert.Equal(["sales", "callback"], conversation.Labels);
        Assert.Equal("+12015550123", (string?)conversation.CustomAttributes!["callback_phone"]);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/filter?page=1", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson(
            """
            {"payload":[
              {"attribute_key":"callback_phone","filter_operator":"equal_to","values":["+12015550123"],"query_operator":"and"},
              {"attribute_key":"labels","filter_operator":"equal_to","values":["callback"],"query_operator":null}
            ]}
            """,
            request.Body);
    }

    [Fact]
    public async Task ToggleStatusSendsTheStatusAndReadsTheOneItHasNow()
    {
        var wire = new ReplayingHandler("phone_conversation_resolved") { Folder = "Chatwoot" };

        var toggled = await Client(wire).Conversations.ToggleStatusAsync(31, new() { Status = ConversationStatus.Resolved }, Cancel);

        Assert.Equal((true, 31, ConversationStatus.Resolved), (toggled.Success, toggled.ConversationId, toggled.CurrentStatus));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/31/toggle_status", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"status":"resolved"}""", request.Body);
    }

    [Fact]
    public async Task ABotHandoffOpenIsReadThoughChatwootSendsNoSuccess()
    {
        var wire = new ReplayingHandler("bot_handoff_opened") { Folder = "Chatwoot" };

        var toggled = await Client(wire).Conversations.ToggleStatusAsync(8, new() { Status = ConversationStatus.Open }, Cancel);

        Assert.Equal((8, ConversationStatus.Open), (toggled.ConversationId, toggled.CurrentStatus));
    }

    [Fact]
    public async Task UpdateCustomAttributesSendsTheWholeSet()
    {
        var wire = new ReplayingHandler(payload: null) { Folder = "Chatwoot" };

        await Client(wire).Conversations.UpdateCustomAttributesAsync(
            1, new() { CustomAttributes = new() { ["visit"] = "first", ["callback_phone"] = "+12015550123" } }, Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/1/custom_attributes", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"custom_attributes":{"visit":"first","callback_phone":"+12015550123"}}""", request.Body);
    }

    [Fact]
    public async Task LabelsAreListed()
    {
        var wire = new ReplayingHandler("conversation_labels") { Folder = "Chatwoot" };

        Assert.Equal(["sales"], await Client(wire).ConversationLabels.ListAsync(1, Cancel));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/conversations/1/labels", ApiToken), (request.Method, request.Url, request.Token));
    }

    // No recorded write answer: the read's {"payload": [...]} stands in, so only the request is checked.
    [Fact]
    public async Task AddSendsTheWholeLabelList()
    {
        var wire = new ReplayingHandler("conversation_labels") { Folder = "Chatwoot" };

        await Client(wire).ConversationLabels.AddAsync(1, new() { Labels = ["sales", "callback"] }, Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/1/labels", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"labels":["sales","callback"]}""", request.Body);
    }

    [Theory]
    [InlineData(null, 2, """{"team_id":2}""")]
    [InlineData(4, null, """{"assignee_id":4}""")]
    public async Task AssignSendsOnlyTheAgentOrTeamGiven(int? assigneeId, int? teamId, string body)
    {
        var wire = new ReplayingHandler(payload: null) { Folder = "Chatwoot" };

        await Client(wire).ConversationAssignments.AssignAsync(18, new() { AssigneeId = assigneeId, TeamId = teamId }, Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/18/assignments", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson(body, request.Body);
    }
}
