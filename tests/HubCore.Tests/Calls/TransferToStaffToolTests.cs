using System.Net;
using System.Text.Json.Nodes;

using AgentCore.Application.Conversation.Commands;

using HubCore.Calls;
using HubCore.Desk;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Calls;

/// <summary>
/// A caller who asks for a person. <c>inbox_hours</c> is a live Chatwoot's: <c>America/Chicago</c>, Monday to Friday
/// 09:00 to 17:00. 2026-09-24 19:05 UTC is Thursday 14:05 there, open; 23:00 UTC is 18:00, closed. The call's Desk
/// conversation is 2, and the one team the saved <c>teams</c> reply holds is <c>probe repairs</c>, 2.
/// </summary>
public sealed class TransferToStaffToolTests
{
    private const string Call = "call_live_1";

    private const string Summary = "Asked why the F80 belt slips after a week.\nWants a technician visit.";

    private static readonly DateTimeOffset Open = new(2026, 9, 24, 19, 5, 0, TimeSpan.Zero);

    private static readonly DateTimeOffset Closed = new(2026, 9, 24, 23, 0, 0, TimeSpan.Zero);

    private static readonly Dictionary<string, string?> Departments = new()
    {
        ["PhoneTransfer:Departments:probe repairs"] = "1101",
        ["PhoneTransfer:Departments:sales"] = "1102",
        ["PhoneTransfer:Departments:operator"] = "1107",
    };

    [Fact]
    public async Task WhileTheOfficeIsOpenTheTransferIsScheduledThenTheNoteTheTeamAndTheOpenAreWritten()
    {
        var wire = Replay("inbox_hours", "message_created", "teams", null, "phone_conversation_resolved");
        var call = new RecordingControl(ChannelCommandResult.Scheduled, wire);

        var answer = await AskAsync(wire, Open, Departments, "Probe Repairs", call);

        Assert.Equal(TransferToStaffTool.Connecting, answer);
        Assert.Equal(
            [
                $"GET http://chatwoot.test/public/api/v1/inboxes/{Inbox}",
                $"POST {Account}/conversations/2/messages {BotToken}",
                $"GET {Account}/teams {ServiceToken}",
                $"POST {Account}/conversations/2/assignments {BotToken}",
                $"POST {Account}/conversations/2/toggle_status {BotToken}",
            ],
            wire.Requests.Select(r => $"{r.Method} {r.Url}{(r.Token is null ? string.Empty : " " + r.Token)}"));

        var note = JsonNode.Parse(wire.Requests[1].Body)!;
        Assert.Equal(($"Handoff — phone, to probe repairs\n\n{Summary}", true), ((string?)note["content"], (bool?)note["private"]));
        AssertJson("""{"team_id":2}""", wire.Requests[3].Body);
        AssertJson("""{"status":"open"}""", wire.Requests[4].Body);

        // Nothing is written for staff until the transfer is scheduled; it runs after the model's answer, by then all is written.
        Assert.Equal(1, call.RequestsAtSend);
        var transfer = Assert.IsType<TransferCommand>(Assert.Single(call.Asked));
        Assert.Equal(new Uri("tel:1101"), transfer.Target);
        Assert.Equal(TransferToStaffTool.TransferFailed, transfer.IfFailed);
    }

    [Fact]
    public async Task ADepartmentWithNoTeamOfThatNameLeavesTheTeamAlone()
    {
        var wire = Replay("inbox_hours", "message_created", "teams", "phone_conversation_resolved");

        var answer = await AskAsync(wire, Open, Departments, "sales", new RecordingControl(ChannelCommandResult.Scheduled, wire));

        Assert.Equal(TransferToStaffTool.Connecting, answer);
        Assert.DoesNotContain(wire.Requests, r => r.Url.EndsWith("/assignments", StringComparison.Ordinal));
        Assert.EndsWith("/toggle_status", wire.Requests[^1].Url, StringComparison.Ordinal);
    }

    [Theory]
    [InlineData("warranty")]
    [InlineData(null)]
    public async Task ADepartmentNotOnTheListGoesToTheOperator(string? department)
    {
        var wire = Replay("inbox_hours", "message_created", "teams", "phone_conversation_resolved");
        var call = new RecordingControl(ChannelCommandResult.Scheduled, wire);

        await AskAsync(wire, Open, Departments, department, call);

        Assert.Equal(new Uri("tel:1107"), Assert.IsType<TransferCommand>(Assert.Single(call.Asked)).Target);
        Assert.StartsWith("Handoff — phone, to operator", (string?)JsonNode.Parse(wire.Requests[1].Body)!["content"], StringComparison.Ordinal);
    }

    [Fact]
    public async Task WhileATestTargetIsSetEveryTransferGoesThere()
    {
        var wire = Replay("inbox_hours", "message_created", "teams", "phone_conversation_resolved");
        var call = new RecordingControl(ChannelCommandResult.Scheduled, wire);

        await AskAsync(wire, Open, new Dictionary<string, string?>(Departments) { ["PhoneTransfer:TestTarget"] = "tel:8610" }, "sales", call);

        Assert.Equal(new Uri("tel:8610"), Assert.IsType<TransferCommand>(Assert.Single(call.Asked)).Target);
    }

    // Nobody answers a transfer while the office is closed: a call that rings out would be a failed transfer. Nothing is
    // kept for a call back either, so the conversation is left as it is.
    [Fact]
    public async Task WhileTheOfficeIsClosedNobodyIsTransferredNothingIsWrittenAndTheCallerIsToldToCallAgain()
    {
        var wire = Replay("inbox_hours");
        var call = new RecordingControl(ChannelCommandResult.Scheduled, wire);

        var answer = await AskAsync(wire, Closed, Departments, "sales", call);

        Assert.Empty(call.Asked);
        Assert.Equal(
            "The office is closed now; it opens Friday 2026-09-25 09:00. Tell the caller, and ask them to call again then.",
            answer);
        Assert.Equal("GET", Assert.Single(wire.Requests).Method);
    }

    [Fact]
    public async Task WithNoDepartmentsSetNobodyIsTransferredAndNothingIsWritten()
    {
        var wire = Replay();
        var call = new RecordingControl(ChannelCommandResult.Scheduled, wire);

        Assert.Equal(TransferToStaffTool.CallAgain, await AskAsync(wire, Open, new Dictionary<string, string?>(), "sales", call));
        Assert.Empty(call.Asked);
        Assert.Empty(wire.Requests);
    }

    // A web chat, or a phone vendor that cannot transfer, answers NotSupported: the caller is asked to call again, and
    // staff are not told of a handoff that does not happen.
    [Theory]
    [InlineData(ChannelCommandResult.NotSupported, TransferToStaffTool.CallAgain)]
    [InlineData(ChannelCommandResult.Ending, TransferToStaffTool.AlreadyEnding)]
    public async Task ACallThatCannotBeTransferredFallsBackAndNothingIsWritten(ChannelCommandResult result, string answer)
    {
        var wire = Replay("inbox_hours", "message_created", "teams", "phone_conversation_resolved");

        Assert.Equal(answer, await AskAsync(wire, Open, Departments, "sales", new RecordingControl(result, wire)));
        Assert.Equal("GET", Assert.Single(wire.Requests).Method);
    }

    // The transfer matters more than the note: a Desk that refuses a step must not keep the caller from a person.
    [Fact]
    public async Task AStepChatwootRefusesIsSkippedAndTheCallIsStillPutThrough()
    {
        var wire = new ReplayingHandler(
            [
                ("inbox_hours", HttpStatusCode.OK),
                ("contact_phone_taken", HttpStatusCode.UnprocessableEntity),
                ("teams", HttpStatusCode.OK),
                ("contact_phone_taken", HttpStatusCode.UnprocessableEntity),
                ("phone_conversation_resolved", HttpStatusCode.OK),
            ])
        { Folder = "Desk" };
        var call = new RecordingControl(ChannelCommandResult.Scheduled, wire);

        Assert.Equal(TransferToStaffTool.Connecting, await AskAsync(wire, Open, Departments, "probe repairs", call));

        Assert.Equal(5, wire.Requests.Count);
        Assert.Single(call.Asked);
    }

    [Fact]
    public async Task ACallWithNoDeskThreadIsStillPutThroughWithNothingWritten()
    {
        var wire = Replay("inbox_hours");
        var call = new RecordingControl(ChannelCommandResult.Scheduled, wire);

        Assert.Equal(TransferToStaffTool.Connecting, await AskAsync(wire, Open, Departments, "sales", call, withThread: false));
        Assert.Equal("GET", Assert.Single(wire.Requests).Method);
        Assert.Single(call.Asked);
    }

    private static async Task<string> AskAsync(
        ReplayingHandler wire,
        DateTimeOffset now,
        IReadOnlyDictionary<string, string?> settings,
        string? department,
        RecordingControl call,
        bool withThread = true)
    {
        await using var host = TestDeskHost.Start(wire, builder => builder.AddPhone(), now, new FakePhoneSystem(), settings);

        await host.Conversations.CreateAsync(Call, Cancel);

        if (withThread)
        {
            await host.Conversations.SetCustomAsync(Call, new ChatwootIds(2, "8b1e2427-90df-4095-a2bb-4eda33160deb").Write(custom: null), Cancel);
        }

        return await host.Get<TransferToStaffTool>().AskAsync(Call, department, Summary, call, Cancel);
    }

    private sealed class RecordingControl(ChannelCommandResult answer, ReplayingHandler wire) : IChannelControl
    {
        public List<ChannelCommand> Asked { get; } = [];

        /// <summary>How many Chatwoot requests had been made when the command was sent.</summary>
        public int RequestsAtSend { get; private set; }

        public ChannelCommandResult Send(ChannelCommand command)
        {
            Asked.Add(command);
            RequestsAtSend = wire.Requests.Count;
            return answer;
        }
    }
}
