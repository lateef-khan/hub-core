using HubCore.Desk;
using HubCore.Handoffs.Bot;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Handoffs.Bot;

/// <summary>
/// The teams and contact fields a handoff picks from, as the service user reads them from a live Chatwoot, kept so a
/// second handoff does not read them again.
/// </summary>
public sealed class ListToolsTests
{
    [Fact]
    public async Task TeamsAreReadOnceAndKept()
    {
        var wire = Replay("teams");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs());
        var tool = host.Get<ListTeamsTool>();

        await tool.ListAsync(Cancel);
        var answer = await tool.ListAsync(Cancel);

        Assert.Equal([new DeskTeam(2, "probe repairs", "Broken machines and parts")], answer.Teams);
        Assert.Equal(($"{Account}/teams", ServiceToken), (Assert.Single(wire.Requests).Url, wire.Requests[0].Token));
    }

    [Fact]
    public async Task ContactFieldsAreReadOnceAndKept()
    {
        var wire = Replay("contact_attribute_definitions");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs());
        var tool = host.Get<ListContactFieldsTool>();

        await tool.ListAsync(Cancel);
        var answer = await tool.ListAsync(Cancel);

        Assert.Equal([new DeskContactField("probe_serial", "Probe Serial", "text", "The serial number on the frame")], answer.Fields);
        Assert.Equal(
            ($"{Account}/custom_attribute_definitions?attribute_model=1", ServiceToken),
            (Assert.Single(wire.Requests).Url, wire.Requests[0].Token));
    }
}
