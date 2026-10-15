using AgentCore.Application.Conversation.Commands;

using HubCore.Calls;
using HubCore.TestKit.Fakes;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Calls;

/// <summary>
/// A caller who asks for a person. <c>inbox_hours</c> is a live Chatwoot's: <c>America/Chicago</c>, Monday to Friday
/// 09:00 to 17:00. 2026-09-24 19:05 UTC is Thursday 14:05 there, open; 23:00 UTC is 18:00, closed.
/// </summary>
public sealed class TransferToStaffToolTests
{
    private static readonly DateTimeOffset Open = new(2026, 9, 24, 19, 5, 0, TimeSpan.Zero);

    private static readonly DateTimeOffset Closed = new(2026, 9, 24, 23, 0, 0, TimeSpan.Zero);

    private static readonly Dictionary<string, string?> Departments = new()
    {
        ["PhoneTransfer:Departments:sales"] = "1101",
        ["PhoneTransfer:Departments:operator"] = "1107",
    };

    [Fact]
    public async Task WhileTheOfficeIsOpenTheCallIsPutThroughToThePickedDepartmentsQueue()
    {
        var call = new RecordingControl(ChannelCommandResult.Scheduled);

        var answer = await AskAsync(Open, Departments, "Sales", call);

        var transfer = Assert.IsType<TransferCommand>(Assert.Single(call.Asked));
        Assert.Equal(new Uri("tel:1101"), transfer.Target);
        Assert.Equal(TransferToStaffTool.TransferFailed, transfer.IfFailed);
        Assert.Equal(TransferToStaffTool.Connecting, answer);
    }

    [Theory]
    [InlineData("warranty")]
    [InlineData(null)]
    public async Task ADepartmentNotOnTheListGoesToTheOperator(string? department)
    {
        var call = new RecordingControl(ChannelCommandResult.Scheduled);

        await AskAsync(Open, Departments, department, call);

        Assert.Equal(new Uri("tel:1107"), Assert.IsType<TransferCommand>(Assert.Single(call.Asked)).Target);
    }

    [Fact]
    public async Task WhileATestTargetIsSetEveryTransferGoesThere()
    {
        var call = new RecordingControl(ChannelCommandResult.Scheduled);

        await AskAsync(Open, new Dictionary<string, string?>(Departments) { ["PhoneTransfer:TestTarget"] = "tel:8610" }, "sales", call);

        Assert.Equal(new Uri("tel:8610"), Assert.IsType<TransferCommand>(Assert.Single(call.Asked)).Target);
    }

    // Nobody answers a transfer while the office is closed: a call that rings out would be a failed transfer.
    [Fact]
    public async Task WhileTheOfficeIsClosedNobodyIsTransferredAndTheAgentOffersACallBack()
    {
        var call = new RecordingControl(ChannelCommandResult.Scheduled);

        var answer = await AskAsync(Closed, Departments, "sales", call);

        Assert.Empty(call.Asked);
        Assert.Equal($"The office is closed now; it opens Friday 2026-09-25 09:00. {TransferToStaffTool.OfferCallBack}", answer);
    }

    [Fact]
    public async Task WithNoDepartmentsSetNobodyIsTransferred()
    {
        var call = new RecordingControl(ChannelCommandResult.Scheduled);

        Assert.Equal(TransferToStaffTool.OfferCallBack, await AskAsync(Open, new Dictionary<string, string?>(), "sales", call));
        Assert.Empty(call.Asked);
    }

    // A web chat, or a phone vendor that cannot transfer, answers NotSupported: the Agent falls back to a call back.
    [Theory]
    [InlineData(ChannelCommandResult.NotSupported, TransferToStaffTool.OfferCallBack)]
    [InlineData(ChannelCommandResult.Ending, TransferToStaffTool.AlreadyEnding)]
    public async Task ACallThatCannotBeTransferredFallsBack(ChannelCommandResult result, string answer)
    {
        Assert.Equal(answer, await AskAsync(Open, Departments, "sales", new RecordingControl(result)));
    }

    private static async Task<string> AskAsync(
        DateTimeOffset now, IReadOnlyDictionary<string, string?> settings, string? department, RecordingControl call)
    {
        await using var host = TestDeskHost.Start(Replay("inbox_hours"), builder => builder.AddPhone(), now, new FakePhoneSystem(), settings);

        return await host.Get<TransferToStaffTool>().AskAsync(department, call, Cancel);
    }

    private sealed class RecordingControl(ChannelCommandResult answer) : IChannelControl
    {
        public List<ChannelCommand> Asked { get; } = [];

        public ChannelCommandResult Send(ChannelCommand command)
        {
            Asked.Add(command);
            return answer;
        }
    }
}
