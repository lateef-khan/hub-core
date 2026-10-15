using HubCore.Chatwoot.Models;
using HubCore.TestKit;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>
/// The account's custom attribute definitions, teams, agents, and inbox members at the wire. The
/// replies are the ones a live Chatwoot sent, kept in <c>Payloads</c>.
/// </summary>
public sealed class AccountClientsTests
{
    [Fact]
    public async Task ContactAttributeDefinitionsAreAskedForByModelNumber()
    {
        var wire = new ReplayingHandler("contact_attribute_definitions") { Folder = "Chatwoot" };

        var definitions = await Client(wire).CustomAttributeDefinitions.ListAsync(CustomAttributeModel.ContactAttribute, Cancel);

        var definition = Assert.Single(definitions);
        Assert.Equal(
            ("probe_serial", "Probe Serial", "text", "The serial number on the frame", CustomAttributeModel.ContactAttribute),
            (definition.AttributeKey, definition.AttributeDisplayName, definition.AttributeDisplayType, definition.AttributeDescription, definition.AttributeModel));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/custom_attribute_definitions?attribute_model=1", ApiToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task TeamsAreListed()
    {
        var wire = new ReplayingHandler("teams") { Folder = "Chatwoot" };

        var team = Assert.Single(await Client(wire).Teams.ListAsync(Cancel));

        Assert.Equal((2, "probe repairs", "Broken machines and parts"), (team.Id, team.Name, team.Description));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/teams", ApiToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task AgentsAreListedWithTheirRoles()
    {
        var wire = new ReplayingHandler("agents") { Folder = "Chatwoot" };

        var agents = await Client(wire).Agents.ListAsync(Cancel);

        Assert.Equal(
            [(1, AccountRole.Administrator), (2, AccountRole.Agent), (3, AccountRole.Agent)],
            agents.Select(a => (a.Id, a.Role)));
        Assert.Equal(("Person 1", "person1@example.test"), (agents[1].AvailableName, agents[1].Email));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("GET", $"{Account}/agents", ApiToken), (request.Method, request.Url, request.Token));
    }

    [Fact]
    public async Task InboxMembersAreAddedAndTheInboxsMembersRead()
    {
        var wire = new ReplayingHandler("inbox_members") { Folder = "Chatwoot" };

        var members = await Client(wire).InboxMembers.AddAsync(new() { InboxId = 1, UserIds = [4] }, Cancel);

        Assert.Equal([3, 2, 4], members.Select(m => m.Id));

        var request = Assert.Single(wire.Requests);
        Assert.Equal(("POST", $"{Account}/inbox_members", ApiToken), (request.Method, request.Url, request.Token));
        AssertJson("""{"inbox_id":1,"user_ids":[4]}""", request.Body);
    }
}
