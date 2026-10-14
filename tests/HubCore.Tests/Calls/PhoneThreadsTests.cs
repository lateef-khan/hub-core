using HubCore.Calls;
using HubCore.Desk;
using HubCore.Handoffs.Bot;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Calls;

/// <summary>
/// Which Desk thread a phone call lands on. The replies are local Chatwoot's:
/// <c>phone_thread_*</c> and <c>contact_shown</c> are conversation 2 (uuid <c>cb019043-…</c>) with contact 3 and a
/// handoff note; the <c>phone_contact*</c> ones are contact 7 with the number <c>+12015550100</c> and conversation 31.
/// </summary>
public sealed class PhoneThreadsTests
{
    private const string Call = "call_live_1";

    private const string VisitorKey3 = "8b1e2427-90df-4095-a2bb-4eda33160deb";

    private const string ContactKey7 = "5f0c6c2e-0000-4000-8000-000000000007";

    private const string Summary = "Asked why the F80 belt slips after a week. Wants a technician visit.";

    [Fact]
    public async Task ACallerWhoseNumberWaitsForACallBackLandsOnThatThreadWithItsHandoffSummary()
    {
        var wire = Replay("conversations_waiting", "phone_thread_handoff_messages", "phone_thread_conversation", "contact_shown");
        await using var host = Start(wire);

        var brief = await host.Get<PhoneThreads>().OpenAsync(Call, "+1 (201) 555-0100", Cancel);

        Assert.Equal(PhoneBrief.Label + "\n\n" + Summary, brief);
        Assert.Equal(new ChatwootIds(1, VisitorKey3), await IdsAsync(host, Call));
        Assert.Equal("+12015550100", CallerNumber.Read((await host.Conversations.GetAsync(Call, Cancel))!.Custom));
        Assert.Equal(
            [
                $"POST {Account}/conversations/filter?page=1 {ServiceToken}",
                $"GET {Account}/conversations/1/messages {ServiceToken}",
                $"GET {Account}/conversations/1 {BotToken}",
                $"GET {Account}/contacts/3 {ServiceToken}",
            ],
            wire.Requests.Select(r => $"{r.Method} {r.Url} {r.Token}"));
    }

    // conversations_waiting_two is the real reply with a second thread, 4, added: the newest waiting thread wins.
    [Fact]
    public async Task OfTwoThreadsWaitingForTheNumberTheNewestWins()
    {
        var wire = Replay("conversations_waiting_two", "phone_thread_handoff_messages", "phone_thread_conversation", "contact_shown");
        await using var host = Start(wire);

        _ = await host.Get<PhoneThreads>().OpenAsync(Call, "+12015550100", Cancel);

        Assert.Equal($"GET {Account}/conversations/4/messages", $"{wire.Requests[1].Method} {wire.Requests[1].Url}");
        Assert.Equal(new ChatwootIds(4, VisitorKey3), await IdsAsync(host, Call));
    }

    [Fact]
    public async Task ACallerStaffSavedLandsOnTheirThreadAndANoteThatIsNoHandoffGivesNoBrief()
    {
        var wire = Replay("conversations_waiting_none", "phone_contacts_found", "phone_contact_conversations", "phone_conversation_messages");
        await using var host = Start(wire);

        Assert.Null(await host.Get<PhoneThreads>().OpenAsync(Call, "+12015550100", Cancel));
        Assert.Equal(new ChatwootIds(31, ContactKey7), await IdsAsync(host, Call));
        Assert.Equal(4, wire.Requests.Count);
    }

    // The thread is the Agent's for the call, so it is not resolved the way the call log resolves the threads it starts.
    // phone_thread_public_callback is the handoff page with note 140 made public: words a Visitor typed are no staff note.
    [Fact]
    public async Task APublicMessageThatLooksLikeAHandoffNoteIsNoBrief()
    {
        var wire = Replay("conversations_waiting", "phone_thread_public_callback", "phone_thread_conversation", "contact_shown");
        await using var host = Start(wire);

        Assert.Null(await host.Get<PhoneThreads>().OpenAsync(Call, "+12015550100", Cancel));
    }

    [Fact]
    public async Task ASavedCallerWithNoThreadGetsANewOneThatStaysWithTheAgent()
    {
        var wire = Replay("conversations_waiting_none", "phone_contacts_found", "phone_contact_conversations_none", "phone_conversation_created");
        await using var host = Start(wire);

        Assert.Null(await host.Get<PhoneThreads>().OpenAsync(Call, "+12015550100", Cancel));
        Assert.Equal(new ChatwootIds(31, ContactKey7), await IdsAsync(host, Call));
        Assert.Equal($"POST {Account}/conversations", $"{wire.Requests[3].Method} {wire.Requests[3].Url}");
        Assert.DoesNotContain(wire.Requests, r => r.Url.EndsWith("/toggle_status", StringComparison.Ordinal));
    }

    [Fact]
    public async Task ANewNumberBecomesAContactNamedByItsNumber()
    {
        var wire = Replay("conversations_waiting_none", "contacts_none", "phone_contact_created", "phone_conversation_created");
        await using var host = Start(wire);

        _ = await host.Get<PhoneThreads>().OpenAsync(Call, "+12015550100", Cancel);

        AssertJson("""{"name":"+1 201-555-0100","phone_number":"+12015550100","inbox_id":1}""", wire.Requests[2].Body);
    }

    [Theory]
    [InlineData(null)]
    [InlineData("anonymous")]
    public async Task ACallerWithNoNumberBecomesANewUnknownCallerWithNoLookup(string? from)
    {
        var wire = Replay("phone_contact_created", "phone_conversation_created");
        await using var host = Start(wire);

        Assert.Null(await host.Get<PhoneThreads>().OpenAsync(Call, from, Cancel));
        Assert.Equal($"POST {Account}/contacts", $"{wire.Requests[0].Method} {wire.Requests[0].Url}");
        AssertJson("""{"name":"Unknown caller","inbox_id":1}""", wire.Requests[0].Body);
        Assert.Null(CallerNumber.Read((await host.Conversations.GetAsync(Call, Cancel))!.Custom));
    }

    private static TestDeskHost Start(ReplayingHandler wire)
        => TestDeskHost.Start(wire, builder => builder.AddPhone(), phone: new FakePhoneSystem());

    private static async Task<ChatwootIds?> IdsAsync(TestDeskHost host, string conversationId)
        => ChatwootIds.Read((await host.Conversations.GetAsync(conversationId, Cancel))!.Custom);
}
