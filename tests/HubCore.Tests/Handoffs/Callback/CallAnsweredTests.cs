using System.Text.Json;

using AgentCore.Application.Cache;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;
using static HubCore.Tests.Handoffs.Callback.CallbackTestHost;

namespace HubCore.Tests.Handoffs.Callback;

/// <summary>
/// The member of staff who answers a call gets the caller's conversation. The number +1 201-555-0123 is contact 1's
/// (<c>contacts_found</c>), whose open conversation 1 is in the Phone inbox (<c>contact_conversations</c>), and Dana,
/// who owns line <see cref="CallbackTestHost.DanasLine"/>, is Desk user 3.
/// </summary>
public sealed class CallAnsweredTests
{
    private const string Number = "+12015550123";

    private static readonly PhoneCall Ringing = new("call-1", PhoneDirection.Inbound, Number, [new PhoneLine(DanasLine, PhoneLineState.Ringing)]);

    private static readonly PhoneCall Answered = Ringing with { Lines = [new PhoneLine(DanasLine, PhoneLineState.Answered)] };

    [Fact]
    public async Task TheStaffMemberWhoseLineAnswersIsGivenTheOpenConversationAsTheBot()
    {
        var wire = Replay("contacts_found", "contact_conversations", null);
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.Answered.OnCallAsync(Answered, Cancel);

        Assert.Equal(
            [
                $"GET {Account}/contacts/search?q=%2B12015550123&page=1 {ServiceToken}",
                $"GET {Account}/contacts/1/conversations {ServiceToken}",
                $"POST {Account}/conversations/1/assignments {BotToken}",
            ],
            wire.Requests.Select(r => $"{r.Method} {r.Url} {r.Token}"));
        AssertJson("""{"assignee_id":3}""", wire.Requests[2].Body);
    }

    [Fact]
    public async Task TheSameLineOnLaterEventsOfTheCallIsGivenOnlyOnce()
    {
        var wire = Replay("contacts_found", "contact_conversations", null);
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.Answered.OnCallAsync(Answered, Cancel);
        await host.Answered.OnCallAsync(Answered, Cancel);

        Assert.Single(wire.Requests, r => r.Method == "POST");
        Assert.Equal(3, wire.Requests.Count);
    }

    [Fact]
    public async Task TheSameLineOnLaterEventsInAHostThatRegisteredNoCacheIsGivenOnlyOnce()
    {
        var wire = Replay("contacts_found", "contact_conversations", null);
        await using var host = CallbackTestHost.Start(wire, cache: PassThroughHybridCache.Instance);
        host.LinkDana();

        await host.Answered.OnCallAsync(Answered, Cancel);
        await host.Answered.OnCallAsync(Answered, Cancel);

        Assert.Single(wire.Requests, r => r.Method == "POST");
    }

    // The ring is not an answer: the member may let it ring out, and the next one answers.
    [Theory]
    [InlineData(PhoneLineState.Ringing)]
    [InlineData(PhoneLineState.Ended)]
    [InlineData(PhoneLineState.Other)]
    public async Task ALineThatDidNotAnswerGetsNothing(PhoneLineState state)
    {
        var wire = Replay("contacts_found");
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.Answered.OnCallAsync(Answered with { Lines = [new PhoneLine(DanasLine, state)] }, Cancel);

        Assert.Empty(wire.Requests);
    }

    // Staff who place a call answer nothing: the caller's own line goes straight to answered.
    [Fact]
    public async Task ACallStaffPlacedAssignsNothing()
    {
        var wire = Replay("contacts_found");
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.Answered.OnCallAsync(Answered with { Direction = PhoneDirection.Outbound }, Cancel);

        Assert.Empty(wire.Requests);
    }

    // The handoff opens the conversation before the transfer, but a slow Desk can show it pending when the first event
    // comes: the next event of the call looks again.
    [Fact]
    public async Task WithNoOpenConversationYetTheNextEventLooksAgain()
    {
        var wire = Replay("contacts_none", "contacts_found", "contact_conversations", null);
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.Answered.OnCallAsync(Answered, Cancel);
        Assert.DoesNotContain(wire.Requests, r => r.Method == "POST");

        await host.Answered.OnCallAsync(Answered, Cancel);
        Assert.Single(wire.Requests, r => r.Method == "POST");
    }

    [Fact]
    public async Task ALineNoPersonOwnsGivesTheConversationToNobodyAndIsNotLookedUpAgain()
    {
        var wire = Replay("contacts_found", "contact_conversations", null);
        await using var host = CallbackTestHost.Start(wire);

        await host.Answered.OnCallAsync(Answered, Cancel);
        await host.Answered.OnCallAsync(Answered, Cancel);

        Assert.DoesNotContain(wire.Requests, r => r.Method == "POST");
        Assert.Equal(2, wire.Requests.Count);
    }

    [Fact]
    public async Task AnOpenConversationInAnotherInboxIsNotGiven()
    {
        var wire = Replay("contacts_found", "contact_conversations", null);
        await using var host = CallbackTestHost.Start(wire, new Dictionary<string, string?> { ["Desk:PhoneInboxId"] = "5" });
        host.LinkDana();

        await host.Answered.OnCallAsync(Answered, Cancel);

        Assert.DoesNotContain(wire.Requests, r => r.Method == "POST");
    }

    [Fact]
    public async Task ACallWithNoCallerNumberAssignsNothing()
    {
        var wire = Replay();
        await using var host = CallbackTestHost.Start(wire);
        host.LinkDana();

        await host.Answered.OnCallAsync(Answered with { OutsideNumber = null }, Cancel);

        Assert.Empty(wire.Requests);
    }
}
