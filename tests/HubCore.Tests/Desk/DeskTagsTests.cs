using System.Text.Json.Nodes;

using HubCore.Desk;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

/// <summary>
/// Labels and custom fields on a conversation. Chatwoot replaces the whole list on each write, so staff's labels and
/// the other fields must survive. <c>conversation_labels</c> and <c>conversation_attributes</c> are a live Chatwoot's:
/// conversation 18 carries the label <c>sales</c> and the custom field <c>visit</c>.
/// </summary>
public sealed class DeskTagsTests
{
    [Fact]
    public async Task ALabelIsAddedBesideTheOnesStaffSetAsTheBot()
    {
        var wire = Replay("conversation_labels", "conversation_labels");

        await Tags(wire).AddLabelAsync(18, "callback", Cancel);

        Assert.Equal(
            [("GET", $"{Account}/conversations/18/labels", BotToken), ("POST", $"{Account}/conversations/18/labels", BotToken)],
            wire.Requests.Select(r => (r.Method, r.Url, r.Token)));
        AssertJson("""{"labels":["sales","callback"]}""", wire.Requests[1].Body);
    }

    [Fact]
    public async Task ALabelTheConversationAlreadyHasIsNotWrittenAgain()
    {
        var wire = Replay("conversation_labels");

        await Tags(wire).AddLabelAsync(18, "sales", Cancel);

        Assert.Equal("GET", Assert.Single(wire.Requests).Method);
    }

    [Fact]
    public async Task AFieldIsSetBesideTheOtherFieldsAsTheBot()
    {
        var wire = Replay("conversation_attributes", null);

        await Tags(wire).SetFieldAsync(18, "callback_phone", "+12015550123", Cancel);

        Assert.Equal(
            [("GET", $"{Account}/conversations/18", BotToken), ("POST", $"{Account}/conversations/18/custom_attributes", BotToken)],
            wire.Requests.Select(r => (r.Method, r.Url, r.Token)));
        AssertJson("""{"custom_attributes":{"visit":"first","callback_phone":"+12015550123"}}""", wire.Requests[1].Body);
    }

    [Fact]
    public async Task TheConversationsWaitingForANumberAreSearchedAsTheServiceUser()
    {
        var wire = Replay("conversations_waiting");

        var found = await Tags(wire).FindAsync("callback_phone", "+12015550123", "callback", Cancel);

        Assert.Equal([1], found);

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/conversations/filter?page=1", ServiceToken), (request.Method, request.Url, request.Token));
        AssertJson(
            """{"payload":[{"attribute_key":"callback_phone","filter_operator":"equal_to","values":["+12015550123"],"query_operator":"and"},{"attribute_key":"labels","filter_operator":"equal_to","values":["callback"],"query_operator":null}]}""",
            request.Body);
    }

    private static DeskTags Tags(HttpMessageHandler wire) => new(Client(wire), Client(wire, ServiceToken));
}
