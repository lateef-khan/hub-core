using System.Text.Json.Nodes;

using AgentCore.Application.Hooks;
using AgentCore.Application.Hooks.Notices;
using AgentCore.Domain.Audit;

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
/// An AI phone call written into its Desk thread. Local Chatwoot kept <c>content_attributes.channel</c> on a line posted
/// this way, and showed it to the Visitor's side too (message 141, 2026-10-04), which the web chat's catch-up relies on.
/// </summary>
public sealed class CallLinesTests
{
    private const string Call = "cw_cb019043-0028-49ac-80e5-b484ff10c0a0_call_live_1";

    private static readonly HookScope Scope = new(Call, "phone", TurnIndex: null, Stage: null, Guid.Empty, 0, DateTimeOffset.UnixEpoch);

    [Fact]
    public async Task TheStartIsAPrivateNoteWithTheCallersNumberFromTheBot()
    {
        var wire = Replay("message_created");
        await using var host = await OnThreadTwoAsync(wire);

        await host.Get<CallLines>().StartedAsync(new CallStarted(Scope, "live_1", "+12015550100", "+18705550199", "openai-live"), Cancel);

        var request = Assert.Single(wire.Requests);
        Assert.Equal($"POST {Account}/conversations/2/messages", $"{request.Method} {request.Url}");
        Assert.Equal(BotToken, request.Token);
        Assert.Equal(("📞 AI phone call from +1 201-555-0100", "outgoing", true), Note(request.Body));
    }

    [Theory]
    [InlineData(Speaker.Caller, "incoming")]
    [InlineData(Speaker.Agent, "outgoing")]
    public async Task EachLineIsPostedAsItsSpeakersAndMarkedAsSaidOnThePhone(Speaker speaker, string messageType)
    {
        var wire = Replay("message_created");
        await using var host = await OnThreadTwoAsync(wire);

        await host.Get<CallLines>().LineAsync(new LineSpoken(Scope, speaker, "My belt slips.", DateTimeOffset.UnixEpoch, DateTimeOffset.UnixEpoch), Cancel);

        var body = JsonNode.Parse(Assert.Single(wire.Requests).Body)!;
        Assert.Equal(("My belt slips.", messageType, "phone"), ((string?)body["content"], (string?)body["message_type"], (string?)body["content_attributes"]!["channel"]));
    }

    // The call is answered before its thread is found, so the first lines can come while the lookup still runs.
    [Fact]
    public async Task ALineSaidBeforeTheThreadWasFoundWaitsForTheLookupThenReachesThatThread()
    {
        var wire = Replay("message_created");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddPhone(), phone: new FakePhoneSystem());
        var found = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        _ = host.Get<PhoneLookups>().Start(Call, async _ =>
        {
            await found.Task;
            await MakeThreadTwoAsync(host);
            return null;
        });

        var posting = host.Get<CallLines>().LineAsync(new LineSpoken(Scope, Speaker.Caller, "Hello?", DateTimeOffset.UnixEpoch, DateTimeOffset.UnixEpoch), Cancel);
        found.SetResult();
        await posting;

        var request = Assert.Single(wire.Requests);
        Assert.Equal($"POST {Account}/conversations/2/messages", $"{request.Method} {request.Url}");
    }

    // The call goes on when the Desk is down; it is only missing from the Desk.
    [Fact]
    public async Task ALineOfACallWhoseLookupFailedIsLeftOutAndDoesNotThrow()
    {
        var wire = Replay();
        await using var host = TestDeskHost.Start(wire, builder => builder.AddPhone(), phone: new FakePhoneSystem());
        var failing = new TaskCompletionSource(TaskCreationOptions.RunContinuationsAsynchronously);
        _ = host.Get<PhoneLookups>().Start(Call, async _ =>
        {
            await failing.Task;
            throw new HttpRequestException("Chatwoot is down.");
        });

        var posting = host.Get<CallLines>().LineAsync(new LineSpoken(Scope, Speaker.Caller, "Hello?", DateTimeOffset.UnixEpoch, DateTimeOffset.UnixEpoch), Cancel);
        failing.SetResult();
        await posting;

        Assert.Empty(wire.Requests);
    }

    [Fact]
    public async Task TheEndIsAPrivateNoteWithTheLengthAndWhy()
    {
        var wire = Replay("message_created");
        await using var host = await OnThreadTwoAsync(wire);

        await host.Get<CallLines>().EndedAsync(
            new ConversationEnded(Scope, ConversationEndReason.CallerHungUp, TerminalStage: null, new CallEnd("live_1", 125.6, "close_requested")), Cancel);

        Assert.Equal(("📞 AI phone call ended after 2 min 6 s: the caller hung up.", "outgoing", true), Note(Assert.Single(wire.Requests).Body));
    }

    // A failed transfer queues a call back the moment it fails, as a web handoff queues one, so the call gate's brief and
    // staff's call-back alert find it the same way.
    [Fact]
    public async Task AFailedTransferQueuesACallBackToTheCallersNumber()
    {
        var wire = Replay("conversation_attributes", null, "conversation_labels", "conversation_labels", "message_created", "phone_conversation_resolved");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddPhone(), phone: new FakePhoneSystem());
        await host.Conversations.CreateAsync(Call, Cancel);
        await host.Conversations.SetCustomAsync(
            Call, CallerNumber.Write(new ChatwootIds(2, "8b1e2427-90df-4095-a2bb-4eda33160deb").Write(custom: null), "+12015550123"), Cancel);

        await host.Get<CallLines>().TransferFailedAsync(Call, Cancel);

        Assert.Equal(
            [
                "GET conversations/2",
                "POST conversations/2/custom_attributes",
                "GET conversations/2/labels",
                "POST conversations/2/labels",
                "POST conversations/2/messages",
                "POST conversations/2/toggle_status",
            ],
            wire.Requests.Select(r => $"{r.Method} {r.Url[(Account.Length + 1)..]}"));
        Assert.All(wire.Requests, request => Assert.Equal(BotToken, request.Token));
        Assert.Equal("+12015550123", JsonNode.Parse(wire.Requests[1].Body)!["custom_attributes"]!["callback_phone"]!.GetValue<string>());
        Assert.Contains("callback", JsonNode.Parse(wire.Requests[3].Body)!["labels"]!.AsArray().Select(l => l!.GetValue<string>()));
        Assert.StartsWith("Call back\n- Phone: +1 201-555-0123", Note(wire.Requests[4].Body).Item1, StringComparison.Ordinal);
        Assert.Equal("open", JsonNode.Parse(wire.Requests[5].Body)!["status"]!.GetValue<string>());
    }

    [Fact]
    public async Task ACallThatEndsAfterAFailedTransferQueuesNoSecondCallBack()
    {
        var wire = Replay("message_created");
        await using var host = await OnThreadTwoAsync(wire);

        await host.Get<CallLines>().EndedAsync(
            new ConversationEnded(Scope, ConversationEndReason.Faulted, TerminalStage: null, new CallEnd("live_1", 61, CallNotes.TransferFailedCause)), Cancel);

        Assert.Single(wire.Requests);
    }

    // A conversation can end with no call on it; only a call's end belongs in the thread.
    [Fact]
    public async Task AnEndWithNoCallPostsNothing()
    {
        var wire = Replay();
        await using var host = await OnThreadTwoAsync(wire);

        await host.Get<CallLines>().EndedAsync(new ConversationEnded(Scope, ConversationEndReason.AgentCompleted, TerminalStage: null, Call: null), Cancel);

        Assert.Empty(wire.Requests);
    }

    [Fact]
    public async Task AConversationWithNoDeskThreadPostsNothing()
    {
        var wire = Replay();
        await using var host = TestDeskHost.Start(wire, builder => builder.AddPhone(), phone: new FakePhoneSystem());
        await host.Conversations.CreateAsync(Call, Cancel);

        await host.Get<CallLines>().LineAsync(new LineSpoken(Scope, Speaker.Caller, "Hello?", DateTimeOffset.UnixEpoch, DateTimeOffset.UnixEpoch), Cancel);

        Assert.Empty(wire.Requests);
    }

    [Theory]
    [InlineData(45.0, ConversationEndReason.TransferredToHuman, "transferred", "📞 AI phone call ended after 45 s: transferred to staff.")]
    [InlineData(61.0, ConversationEndReason.Faulted, "transfer_failed", "📞 AI phone call ended after 1 min 1 s: the transfer to staff failed.")]
    [InlineData(8.0, ConversationEndReason.Faulted, "sideband_failed", "📞 AI phone call ended after 8 s: the call failed.")]
    public void TheEndNoteSaysWhyInPlainWords(double seconds, ConversationEndReason reason, string cause, string note)
    {
        Assert.Equal(note, CallNotes.Ended(seconds, reason, cause));
    }

    [Fact]
    public async Task ACallerWithNoNumberIsAnUnknownNumber()
    {
        await using var host = TestDeskHost.Start(Replay(), builder => builder.AddPhone(), phone: new FakePhoneSystem());

        Assert.Equal("📞 AI phone call from an unknown number", host.Get<CallNotes>().Started("anonymous"));
    }

    private static (string?, string?, bool?) Note(string body)
    {
        var note = JsonNode.Parse(body)!;
        return ((string?)note["content"], (string?)note["message_type"], (bool?)note["private"]);
    }

    private static async Task<TestDeskHost> OnThreadTwoAsync(ReplayingHandler wire)
    {
        var host = TestDeskHost.Start(wire, builder => builder.AddPhone(), phone: new FakePhoneSystem());

        await MakeThreadTwoAsync(host);

        return host;
    }

    private static async Task MakeThreadTwoAsync(TestDeskHost host)
    {
        await host.Conversations.CreateAsync(Call, Cancel);
        await host.Conversations.SetCustomAsync(Call, new ChatwootIds(2, "8b1e2427-90df-4095-a2bb-4eda33160deb").Write(custom: null), Cancel);
    }
}
