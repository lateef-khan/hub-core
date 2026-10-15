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
/// Which Desk thread a phone call lands on, in the Phone inbox (1). The replies are local Chatwoot's, the
/// <c>phone_thread_*</c> ones with the note's heading written as the Hub writes it now; the <c>phone_contact*</c> ones are
/// contact 7 with the number <c>+12015550100</c> and conversation 31.
/// </summary>
public sealed class PhoneThreadsTests
{
    private const string Call = "call_live_1";

    private const string ContactKey7 = "5f0c6c2e-0000-4000-8000-000000000007";

    private const string Summary = "Asked why the F80 belt slips after a week. Wants a technician visit.";

    [Fact]
    public async Task ACallerStaffSavedLandsOnTheirThreadWithItsHandoffSummary()
    {
        var wire = Replay("phone_contacts_found", "phone_contact_conversations", "phone_thread_handoff_messages");
        await using var host = Start(wire);

        var brief = await host.Get<PhoneThreads>().OpenAsync(Call, "+1 (201) 555-0100", Cancel);

        Assert.Equal(PhoneBrief.Label + "\n\n" + Summary, brief);
        Assert.Equal(new ChatwootIds(31, ContactKey7), await IdsAsync(host, Call));
        Assert.Equal("+12015550100", CallerNumber.Read((await host.Conversations.GetAsync(Call, Cancel))!.Custom));
        Assert.Equal(
            [
                $"GET {Account}/contacts/search?q=%2B12015550100&page=1 {ServiceToken}",
                $"GET {Account}/contacts/7/conversations {ServiceToken}",
                $"GET {Account}/conversations/31/messages {ServiceToken}",
            ],
            wire.Requests.Select(r => $"{r.Method} {r.Url} {r.Token}"));
    }

    [Fact]
    public async Task ANoteThatIsNoHandoffGivesNoBrief()
    {
        var wire = Replay("phone_contacts_found", "phone_contact_conversations", "phone_conversation_messages");
        await using var host = Start(wire);

        Assert.Null(await host.Get<PhoneThreads>().OpenAsync(Call, "+12015550100", Cancel));
        Assert.Equal(new ChatwootIds(31, ContactKey7), await IdsAsync(host, Call));
        Assert.Equal(3, wire.Requests.Count);
    }

    // The thread is the Agent's for the call, so it is not resolved the way the call log resolves the threads it starts.
    // phone_thread_public_callback is the handoff page with note 140 made public: words a Visitor typed are no staff note.
    [Fact]
    public async Task APublicMessageThatLooksLikeAHandoffNoteIsNoBrief()
    {
        var wire = Replay("phone_contacts_found", "phone_contact_conversations", "phone_thread_public_callback");
        await using var host = Start(wire);

        Assert.Null(await host.Get<PhoneThreads>().OpenAsync(Call, "+12015550100", Cancel));
    }

    [Fact]
    public async Task ASavedCallerWithNoThreadGetsANewOneThatStaysWithTheAgent()
    {
        var wire = Replay("phone_contacts_found", "phone_contact_conversations_none", "phone_conversation_created");
        await using var host = Start(wire);

        Assert.Null(await host.Get<PhoneThreads>().OpenAsync(Call, "+12015550100", Cancel));
        Assert.Equal(new ChatwootIds(31, ContactKey7), await IdsAsync(host, Call));
        Assert.Equal($"POST {Account}/conversations", $"{wire.Requests[2].Method} {wire.Requests[2].Url}");
        Assert.DoesNotContain(wire.Requests, r => r.Url.EndsWith("/toggle_status", StringComparison.Ordinal));
    }

    [Fact]
    public async Task ANewNumberBecomesAContactNamedByItsNumber()
    {
        var wire = Replay("contacts_none", "phone_contact_created", "phone_conversation_created");
        await using var host = Start(wire);

        _ = await host.Get<PhoneThreads>().OpenAsync(Call, "+12015550100", Cancel);

        AssertJson("""{"name":"+1 201-555-0100","phone_number":"+12015550100","inbox_id":1}""", wire.Requests[1].Body);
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
