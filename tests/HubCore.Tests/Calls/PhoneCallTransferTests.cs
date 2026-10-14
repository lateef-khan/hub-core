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

public sealed class PhoneCallTransferTests
{
    private const string Call = "cw_cb019043-0028-49ac-80e5-b484ff10c0a0_call_live_1";

    private static readonly TransferCommand ToSales = new(new Uri("tel:1101"));

    private static readonly ChannelCommandContext OnTheCall = new()
    {
        ConversationId = Call,
        Headers = new Dictionary<string, string> { ["X-Call-Id"] = "live_1" },
    };

    [Fact]
    public async Task ACallThePhoneSystemTookIsTransferredAndNobodyIsCalledBack()
    {
        var phone = new FakePhoneSystem(takes: true);
        var chatwoot = Replay();
        await using var host = await StartAsync(chatwoot, phone);

        var outcome = await TransferAsync(host);

        Assert.Equal(CallTransferOutcome.Taken, outcome);
        Assert.Empty(chatwoot.Requests);
        var handed = Assert.Single(phone.Handed);
        Assert.Equal((Call, "live_1"), (handed.ConversationId, handed.Headers["X-Call-Id"]));
    }

    [Fact]
    public async Task ACallThePhoneSystemRefusedIsQueuedForACallBack()
    {
        var chatwoot = QueueReplies();
        await using var host = await StartAsync(chatwoot, new FakePhoneSystem(takes: false));

        var outcome = await TransferAsync(host);

        Assert.Equal(CallTransferOutcome.NotTaken, outcome);
        Assert.Contains($"POST {Account}/conversations/2/toggle_status", chatwoot.Requests.Select(r => $"{r.Method} {r.Url}"));
    }

    // The caller is told a note was left whenever the transfer did not go through, so a fault must queue one too.
    [Fact]
    public async Task ACallThePhoneSystemFailedOnIsQueuedForACallBack()
    {
        var chatwoot = QueueReplies();
        await using var host = await StartAsync(chatwoot, new FakePhoneSystem(throws: new InvalidOperationException("The phone system is not set up.")));

        var outcome = await TransferAsync(host);

        Assert.Equal(CallTransferOutcome.NotTaken, outcome);
        Assert.Contains($"POST {Account}/conversations/2/toggle_status", chatwoot.Requests.Select(r => $"{r.Method} {r.Url}"));
    }

    private static ReplayingHandler QueueReplies()
        => Replay("conversation_attributes", null, "conversation_labels", "conversation_labels", "message_created", "phone_conversation_resolved");

    private static async Task<TestDeskHost> StartAsync(ReplayingHandler chatwoot, FakePhoneSystem phone)
    {
        var host = TestDeskHost.Start(chatwoot, builder => builder.AddPhone(), phone: phone);

        await host.Conversations.CreateAsync(Call, Cancel);
        await host.Conversations.SetCustomAsync(
            Call, CallerNumber.Write(new ChatwootIds(2, "8b1e2427-90df-4095-a2bb-4eda33160deb").Write(custom: null), "+12015550123"), Cancel);

        return host;
    }

    private static Task<CallTransferOutcome> TransferAsync(TestDeskHost host)
        => host.Get<IChannelCommandHandler<TransferCommand, CallTransferOutcome>>().HandleAsync(ToSales, OnTheCall, Cancel);
}
