using Xunit;

using static HubCore.Tests.Desk.TestDesk;
using static HubCore.Tests.Handoffs.Callback.CallbackTestHost;

namespace HubCore.Tests.Handoffs.Callback;

/// <summary>
/// Staff dial a number a Visitor left. In a live Desk, conversation 1 waits for a call back with the labels
/// <c>sales</c> and <c>callback</c> (<c>conversations_waiting</c>), and Dana is Desk user 3.
/// </summary>
public sealed class CallbackCalledTests
{
    private const string Number = "+12015550123";

    private static readonly PhoneCall FromDana = new("call-1", PhoneDirection.Outbound, Number, [new PhoneLine(DanasLine, PhoneLineState.Answered)]);

    [Fact]
    public async Task DialingAWaitingNumberGivesTheChatToWhoeverDialed()
    {
        var wire = Replay("conversations_waiting", null);
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.CallbackCalled.OnCallAsync(FromDana, Cancel);

        Assert.Equal(
            [
                $"POST {Account}/conversations/filter?page=1 {ServiceToken}",
                $"POST {Account}/conversations/1/assignments {BotToken}",
            ],
            wire.Requests.Select(r => $"{r.Method} {r.Url} {r.Token}"));
        AssertJson(
            """{"payload":[{"attribute_key":"callback_phone","filter_operator":"equal_to","values":["+12015550123"],"query_operator":"and"},{"attribute_key":"labels","filter_operator":"equal_to","values":["callback"],"query_operator":null}]}""",
            wire.Requests[0].Body);
        AssertJson("""{"assignee_id":3}""", wire.Requests[1].Body);
    }

    [Fact]
    public async Task TheLabelAndTheFieldComeFromTheSettings()
    {
        var wire = Replay("conversations_waiting", null);
        await using var host = CallbackTestHost.Start(
            wire,
            new Dictionary<string, string?> { ["Callback:Label"] = "ring-back", ["Callback:PhoneField"] = "ring_back_phone" });
        host.LinkDana();

        await host.CallbackCalled.OnCallAsync(FromDana, Cancel);

        AssertJson(
            """{"payload":[{"attribute_key":"ring_back_phone","filter_operator":"equal_to","values":["+12015550123"],"query_operator":"and"},{"attribute_key":"labels","filter_operator":"equal_to","values":["ring-back"],"query_operator":null}]}""",
            wire.Requests[0].Body);
    }

    [Fact]
    public async Task TheNextEventOfTheSameCallChangesNothing()
    {
        var wire = Replay("conversations_waiting", null);
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.CallbackCalled.OnCallAsync(FromDana, Cancel);
        await host.CallbackCalled.OnCallAsync(FromDana with { Lines = [new PhoneLine(DanasLine, PhoneLineState.Ended)] }, Cancel);

        Assert.Equal(2, wire.Requests.Count);
    }

    [Fact]
    public async Task ALineWhoseOwnerIsNoPersonChangesNothing()
    {
        var wire = Replay("conversations_waiting");
        await using var host = CallbackTestHost.Start(wire);

        await host.CallbackCalled.OnCallAsync(FromDana, Cancel);

        Assert.Empty(wire.Requests);
    }

    [Fact]
    public async Task DialingANumberNobodyLeftChangesNothing()
    {
        var wire = Replay("conversations_waiting_none");
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.CallbackCalled.OnCallAsync(FromDana, Cancel);

        Assert.DoesNotContain(wire.Requests, r => r.Url.EndsWith("/assignments", StringComparison.Ordinal));
    }

    [Fact]
    public async Task AnInboundCallIsNotACallBack()
    {
        var wire = Replay("conversations_waiting");
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.CallbackCalled.OnCallAsync(FromDana with { Direction = PhoneDirection.Inbound }, Cancel);

        Assert.Empty(wire.Requests);
    }
}
