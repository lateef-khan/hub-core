using System.Net;
using System.Text.Encodings.Web;
using System.Text.Json;
using System.Text.Json.Nodes;

using HubCore.Desk;
using HubCore.Handoffs.Bot;
using HubCore.TestKit;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Handoffs.Bot;

/// <summary>
/// The handoff into the Desk. Chatwoot's answers are a live Chatwoot's: conversation 18 is with contact 20, already
/// labelled <c>sales</c>, and the one contact field is <c>probe_serial</c>. Each call is checked with the identity it acts
/// as: the bot hands off and writes the note, the service user changes the contact. 2026-09-24 19:05 UTC is Thursday
/// 14:05 at the office (<c>inbox_hours</c>), open; 23:00 UTC is 18:00, closed.
/// </summary>
public sealed class RequestHumanToolTests
{
    private const string Chat = "cw_e86f9a8c-9b8c-4b84-9c3b-16b72acdbea1";

    private static readonly DateTimeOffset Open = new(2026, 9, 24, 19, 5, 0, TimeSpan.Zero);

    private static readonly DateTimeOffset Closed = new(2026, 9, 24, 23, 0, 0, TimeSpan.Zero);

    // The chat is opened before the note is written: the Desk sounds for a message in an open chat, never in a pending one.
    [Fact]
    public async Task TheTeamTheContactTheStatusAndTheNoteAreSetInOrder()
    {
        var wire = Replay(
            "conversation_shown",
            null,
            "contact_attribute_definitions",
            "contact_updated",
            "phone_conversation_resolved",
            "message_created",
            "inbox_hours");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs(), Open);

        var answer = await AskAsync(host, new HumanRequest(
            2,
            new Dictionary<string, string> { ["probe_serial"] = " SN123 ", ["not_a_field"] = "x" },
            "What they want\n- A technician visit"));

        Assert.Equal("A person from our team will reply here in this chat. Your code is 18.", answer.Note);

        Assert.Equal(
            [
                "bot GET conversations/18",
                "bot assignments {\"team_id\":2}",
                "service custom_attribute_definitions",
                "service contacts/20 {\"custom_attributes\":{\"probe_serial\":\"SN123\"}}",
                "bot toggle_status {\"status\":\"open\"}",
                "bot messages note",
                "public inbox hours",
            ],
            Steps(wire));

        Assert.Equal("Handoff — web chat\n\nWhat they want\n- A technician visit", NoteOf(wire));
    }

    [Fact]
    public async Task WhileTheOfficeIsClosedTheVisitorIsToldWhenItOpens()
    {
        var wire = Replay("conversation_shown", "phone_conversation_resolved", "message_created", "inbox_hours");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs(), Closed);

        var answer = await AskAsync(host, new HumanRequest(TeamId: null, ContactFields: null, "What they want\n- A call"));

        Assert.Equal(
            "The office is closed now. A person from our team will reply here in this chat when it opens, Friday 2026-09-25 09:00. Your code is 18.",
            answer.Note);
        Assert.Equal(["bot GET conversations/18", "bot toggle_status {\"status\":\"open\"}", "bot messages note", "public inbox hours"], Steps(wire));
    }

    [Fact]
    public async Task NoPhoneNoEmailNoLabelAndNoCallBackAreAskedOrPromised()
    {
        var wire = Replay("conversation_shown", "phone_conversation_resolved", "message_created", "inbox_hours");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs(), Open);

        var answer = await AskAsync(host, new HumanRequest(TeamId: null, ContactFields: null, "What they want\n- A call"));

        Assert.DoesNotContain("call", answer.Note, StringComparison.OrdinalIgnoreCase);
        Assert.DoesNotContain(wire.Requests, r => r.Url.Contains("/labels", StringComparison.Ordinal) || r.Url.Contains("/contacts/", StringComparison.Ordinal));
        Assert.DoesNotContain("Phone", NoteOf(wire), StringComparison.Ordinal);
    }

    // The status and the note matter more than a team Chatwoot refuses.
    [Fact]
    public async Task ATeamChatwootRefusesDoesNotStopTheHandoff()
    {
        var wire = ReplayWithStatus(
            [
                ("conversation_shown", HttpStatusCode.OK),
                ("contact_phone_taken", HttpStatusCode.UnprocessableEntity),
                ("phone_conversation_resolved", HttpStatusCode.OK),
                ("message_created", HttpStatusCode.OK),
                ("inbox_hours", HttpStatusCode.OK),
            ]);
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs(), Open);

        var answer = await AskAsync(host, new HumanRequest(2, ContactFields: null, "What they want\n- A call"));

        Assert.EndsWith("Your code is 18.", answer.Note, StringComparison.Ordinal);
        Assert.Equal(["bot GET conversations/18", "bot assignments {\"team_id\":2}", "bot toggle_status {\"status\":\"open\"}", "bot messages note", "public inbox hours"], Steps(wire));
    }

    [Fact]
    public async Task OfficeHoursTheDeskCannotGiveLeaveTheAnswerWithoutThem()
    {
        var wire = ReplayWithStatus(
            [
                ("conversation_shown", HttpStatusCode.OK),
                ("phone_conversation_resolved", HttpStatusCode.OK),
                ("message_created", HttpStatusCode.OK),
                (null, HttpStatusCode.NotFound),
            ]);
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs(), Open);

        var answer = await AskAsync(host, new HumanRequest(TeamId: null, ContactFields: null, "What they want\n- A call"));

        Assert.Equal("A person from our team will reply here in this chat. Your code is 18.", answer.Note);
    }

    [Fact]
    public async Task AChatTheDeskDoesNotHoldCannotBeHandedOff()
    {
        var wire = Replay("conversation_shown");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs());
        await host.Conversations.CreateAsync("signed-in-thread", Cancel);

        var answer = await host.Get<RequestHumanTool>().AskAsync(
            "signed-in-thread", new HumanRequest(null, null, "What they want\n- A call"), Cancel);

        Assert.Equal(RequestHumanTool.NotAChatwootChat, answer.Note);
        Assert.Empty(wire.Requests);
    }

    private static async Task<RequestHumanAnswer> AskAsync(TestDeskHost host, HumanRequest request)
    {
        await host.Conversations.CreateAsync(Chat, Cancel);
        await host.Conversations.SetCustomAsync(Chat, new ChatwootIds(18, "probe-visitor-key-1").Write(custom: null), Cancel);

        return await host.Get<RequestHumanTool>().AskAsync(Chat, request, Cancel);
    }

    private static ReplayingHandler ReplayWithStatus(IReadOnlyList<(string? Payload, HttpStatusCode Status)> replies)
        => new(replies) { Folder = "Desk" };

    /// <summary>Each request, in a short form: who sent it, the route's tail, and what it sent.</summary>
    private static IReadOnlyList<string> Steps(ReplayingHandler wire)
        => [.. wire.Requests.Select(r => IdentityOf(r.Token) + " " + r.Url switch
        {
            var url when url.EndsWith("/conversations/18", StringComparison.Ordinal) => "GET conversations/18",
            var url when url.EndsWith("/assignments", StringComparison.Ordinal) => "assignments " + r.Body,
            var url when url.EndsWith("/toggle_status", StringComparison.Ordinal) => "toggle_status " + r.Body,
            var url when url.EndsWith("/custom_attributes", StringComparison.Ordinal) => "custom_attributes " + Plain(r.Body),
            var url when url.Contains("/public/api/", StringComparison.Ordinal) => "inbox hours",
            var url when url.EndsWith("/messages", StringComparison.Ordinal) => "messages note",
            var url when url.Contains("custom_attribute_definitions", StringComparison.Ordinal) => "custom_attribute_definitions",
            _ => "contacts/20 " + Plain(r.Body),
        })];

    private static string IdentityOf(string? token)
        => token switch
        {
            BotToken => "bot",
            ServiceToken => "service",
            null => "public",
            _ => "unknown",
        };

    /// <summary>The JSON without escapes, such as <c>+</c> for <c>+</c>, so it reads as written.</summary>
    private static string Plain(string json)
        => JsonNode.Parse(json)!.ToJsonString(new JsonSerializerOptions { Encoder = JavaScriptEncoder.UnsafeRelaxedJsonEscaping });

    private static string NoteOf(ReplayingHandler wire)
    {
        var note = JsonNode.Parse(wire.Requests.Single(r => r.Url.EndsWith("/messages", StringComparison.Ordinal)).Body)!;

        Assert.True(note["private"]!.GetValue<bool>());

        return note["content"]!.GetValue<string>();
    }
}
