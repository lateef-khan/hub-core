using System.Text.Json;

using AgentCore.Application.Cache;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;
using static HubCore.Tests.Handoffs.Callback.CallbackTestHost;

namespace HubCore.Tests.Handoffs.Callback;

/// <summary>
/// A ring on Dana's line from +1 201-555-0123. In a live Desk the number is contact 1's (<c>contacts_found</c>), whose
/// open conversation 1, in the Phone inbox, is given to team <c>service</c> (<c>contact_conversations</c>), and Dana is Desk user 3.
/// </summary>
public sealed class CallRingAlertTests
{
    private const string Number = "+12015550123";

    private static readonly PhoneCall Ring = new("call-1", PhoneDirection.Inbound, Number, [new PhoneLine(DanasLine, PhoneLineState.Ringing)]);

    [Fact]
    public async Task ARingPostsOneNoteThatMentionsWhoseLineItIs()
    {
        var wire = Replay("contacts_found", "contact_conversations", "message_created");
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.RingAlert.OnCallAsync(Ring, Cancel);
        await host.RingAlert.OnCallAsync(Ring, Cancel);

        Assert.Equal(
            [
                $"GET {Account}/contacts/search?q=%2B12015550123&page=1 {ServiceToken}",
                $"GET {Account}/contacts/1/conversations {ServiceToken}",
                $"POST {Account}/conversations/1/messages {BotToken}",
            ],
            wire.Requests.Select(r => $"{r.Method} {r.Url} {r.Token}"));

        var note = JsonDocument.Parse(wire.Requests[^1].Body).RootElement;
        Assert.Equal(
            "📞 +1 201-555-0123 is calling now — code 1. [@Dana Test](mention://user/3/Dana%20Test)",
            note.GetProperty("content").GetString());
        Assert.True(note.GetProperty("private").GetBoolean());
    }

    [Fact]
    public async Task ARingTwiceInAHostThatRegisteredNoCachePostsOneNote()
    {
        // AgentCore's own cache, which a host gets when it registers none, stores nothing.
        var wire = Replay("contacts_found", "contact_conversations", "message_created");
        await using var host = CallbackTestHost.Start(wire, cache: PassThroughHybridCache.Instance);
        host.LinkDana();

        await host.RingAlert.OnCallAsync(Ring, Cancel);
        await host.RingAlert.OnCallAsync(Ring, Cancel);

        Assert.Single(wire.Requests, r => r.Method == "POST");
    }

    [Fact]
    public async Task ALineNoMemberOfStaffOwnsMentionsTheConversationsTeam()
    {
        var wire = Replay("contacts_found", "contact_conversations", "message_created");
        await using var host = CallbackTestHost.Start(wire);

        await host.RingAlert.OnCallAsync(Ring, Cancel);

        Assert.Equal("📞 +1 201-555-0123 is calling now — code 1. [@service](mention://team/1/service)", NoteContent(wire));
    }

    [Fact]
    public async Task WithNoTeamEitherTheFallbackTeamIsMentioned()
    {
        var wire = Replay("contacts_found", "contact_conversations_no_team", "teams", "message_created");
        await using var host = CallbackTestHost.Start(wire, new Dictionary<string, string?> { ["Callback:FallbackTeamId"] = "2" });

        await host.RingAlert.OnCallAsync(Ring, Cancel);

        Assert.Equal(
            "📞 +1 201-555-0123 is calling now — code 1. [@probe repairs](mention://team/2/probe%20repairs)",
            NoteContent(wire));
        Assert.Equal((ServiceToken, BotToken), (wire.Requests[2].Token, wire.Requests[3].Token));
    }

    // No owner email, no Person, or no ready Desk link, and the conversation has no team to fall back on.
    [Theory]
    [InlineData(NoOwner)]
    [InlineData(NoPerson)]
    [InlineData(NoReadyLink)]
    public async Task ALineWithNoPersonBehindItGetsTheNoteWithNoMention(string gap)
    {
        var wire = Replay("contacts_found", "contact_conversations_no_team", "message_created");
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana(ready: gap != NoReadyLink);

        if (gap == NoOwner)
        {
            host.Phone.LineOwners.Clear();
        }

        if (gap == NoPerson)
        {
            host.People.Persons.Clear();
        }

        await host.RingAlert.OnCallAsync(Ring, Cancel);

        Assert.Equal("📞 +1 201-555-0123 is calling now — code 1.", NoteContent(wire));
    }

    [Fact]
    public async Task StaffPlacingTheCallAreTold()
    {
        var wire = Replay("contacts_found", "contact_conversations", "message_created");
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();
        var call = Ring with { Direction = PhoneDirection.Outbound, Lines = [new PhoneLine(DanasLine, PhoneLineState.Answered)] };

        await host.RingAlert.OnCallAsync(call, Cancel);

        Assert.Equal("📞 Calling +1 201-555-0123 now — code 1. [@Dana Test](mention://user/3/Dana%20Test)", NoteContent(wire));
    }

    [Theory]
    [InlineData(PhoneLineState.Answered)]
    [InlineData(PhoneLineState.Ended)]
    [InlineData(PhoneLineState.Other)]
    public async Task AnInboundLineThatIsNotRingingIsNotToldAbout(PhoneLineState state)
    {
        var wire = Replay("contacts_found");
        await using var host = CallbackTestHost.Start(wire);

        await host.RingAlert.OnCallAsync(Ring with { Lines = [new PhoneLine(DanasLine, state)] }, Cancel);

        Assert.Empty(wire.Requests);
    }

    // The same contact may have an open web chat in the Chat inbox; only the Phone inbox's conversation is rung into.
    [Fact]
    public async Task AnOpenConversationInAnotherInboxIsNotRungInto()
    {
        var wire = Replay("contacts_found", "contact_conversations");
        await using var host = CallbackTestHost.Start(wire, new Dictionary<string, string?> { ["Desk:PhoneInboxId"] = "5" });

        await host.RingAlert.OnCallAsync(Ring, Cancel);

        Assert.DoesNotContain(wire.Requests, r => r.Method == "POST");
    }

    [Fact]
    public async Task ACallerWhoNeverAskedForAPersonGetsNoNote()
    {
        var wire = Replay("contacts_none");
        await using var host = CallbackTestHost.Start(wire);

        await host.RingAlert.OnCallAsync(Ring, Cancel);
        await host.RingAlert.OnCallAsync(Ring, Cancel);

        Assert.Equal("GET", Assert.Single(wire.Requests).Method);
    }

    private const string NoOwner = "no owner";

    private const string NoPerson = "no person";

    private const string NoReadyLink = "no ready link";

    private static string NoteContent(HubCore.TestKit.ReplayingHandler wire)
        => JsonDocument.Parse(wire.Requests[^1].Body).RootElement.GetProperty("content").GetString()!;
}
