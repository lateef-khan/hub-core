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
/// labelled <c>sales</c> with custom field <c>visit</c>, and the one contact field is <c>probe_serial</c>. Each call is
/// checked with the identity it acts as: the bot hands off and writes the queue, the service user changes the contact.
/// </summary>
public sealed class RequestHumanToolTests
{
    private const string Chat = "cw_e86f9a8c-9b8c-4b84-9c3b-16b72acdbea1";

    [Fact]
    public async Task TheTeamTheCallBackTheContactTheNoteAndTheStatusAreSetInOrder()
    {
        var wire = Replay(
            "conversation_shown",
            null,
            "conversation_attributes",
            null,
            "conversation_labels",
            "conversation_labels",
            "contact_updated",
            "contact_attribute_definitions",
            "contact_updated",
            "message_created",
            "phone_conversation_resolved");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs(), settings: new Dictionary<string, string?> { ["Callback:Promise"] = "within 2 hours, Mon-Fri 9-5" });

        var answer = await AskAsync(host, new HumanRequest(
            "(201) 555-0123",
            "Dana@Example.com",
            2,
            new Dictionary<string, string> { ["probe_serial"] = " SN123 ", ["not_a_field"] = "x" },
            "What they want\n- A technician visit"));

        Assert.Equal(
            "We will call you at +1 201-555-0123 within 2 hours, Mon-Fri 9-5. Your code is 18. If you call us first, give that code.",
            answer.Note);

        Assert.Equal(
            [
                "bot GET conversations/18",
                "bot assignments {\"team_id\":2}",
                "bot GET conversations/18",
                "bot custom_attributes {\"custom_attributes\":{\"visit\":\"first\",\"callback_phone\":\"+12015550123\"}}",
                "bot GET labels",
                "bot labels {\"labels\":[\"sales\",\"callback\"]}",
                "service contacts/20 email=dana@example.com",
                "service custom_attribute_definitions",
                "service contacts/20 {\"custom_attributes\":{\"probe_serial\":\"SN123\"}}",
                "bot messages note",
                "bot toggle_status {\"status\":\"open\"}",
            ],
            Steps(wire));

        Assert.Equal(
            "Call back\n- Phone: +1 201-555-0123\n- Email: dana@example.com (saved on the contact)\n\nWhat they want\n- A technician visit",
            NoteOf(wire));
    }

    [Fact]
    public async Task TheQueueIsNamedByTheCallbackSettings()
    {
        var wire = Replay("conversation_shown", "conversation_attributes", null, "conversation_labels", "conversation_labels", "message_created", "phone_conversation_resolved");
        await using var host = TestDeskHost.Start(
            wire,
            builder => builder.AddHandoffs(),
            settings: new Dictionary<string, string?> { ["Callback:Label"] = "ring-me", ["Callback:PhoneField"] = "ring_phone" });

        await AskAsync(host, new HumanRequest("(201) 555-0123", Email: null, TeamId: null, ContactFields: null, "What they want\n- A call"));

        var steps = Steps(wire);
        Assert.Contains("bot custom_attributes {\"custom_attributes\":{\"visit\":\"first\",\"ring_phone\":\"+12015550123\"}}", steps);
        Assert.Contains("bot labels {\"labels\":[\"sales\",\"ring-me\"]}", steps);
    }

    [Fact]
    public async Task ANumberThatCannotBeReadIsNotSavedAndIsNamedInTheNote()
    {
        var wire = Replay("conversation_shown", "message_created", "phone_conversation_resolved");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs());

        var answer = await AskAsync(host, new HumanRequest("12", Email: null, TeamId: null, ContactFields: null, "What they want\n- A call"));

        Assert.Equal(RequestHumanTool.NoPhoneNote + RequestHumanTool.BadPhoneNote + " Your code is 18.", answer.Note);
        Assert.DoesNotContain(wire.Requests, r => r.Url.Contains("/contacts/", StringComparison.Ordinal));
        Assert.StartsWith("Call back\n- Phone: 12 (not valid)\n", NoteOf(wire));
    }

    [Fact]
    public async Task AnEmailChatwootRefusesIsNamedInTheNoteWithItsReasonAndTheHandoffGoesOn()
    {
        var wire = ReplayWithStatus(
            [
                ("conversation_shown", HttpStatusCode.OK),
                ("contact_phone_taken", HttpStatusCode.UnprocessableEntity),
                ("message_created", HttpStatusCode.OK),
                ("phone_conversation_resolved", HttpStatusCode.OK),
            ]);
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs());

        await AskAsync(host, new HumanRequest(Phone: null, "dana@example.com", TeamId: null, ContactFields: null, "What they want\n- A call"));

        Assert.StartsWith(
            "Call back\n- Phone: none given\n- Email: dana@example.com (not saved: Phone number has already been taken)\n",
            NoteOf(wire));
        Assert.EndsWith("/toggle_status", wire.Requests[^1].Url, StringComparison.Ordinal);
    }

    [Fact]
    public async Task AChatTheDeskDoesNotHoldCannotBeHandedOff()
    {
        var wire = Replay("conversation_shown");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs());
        await host.Conversations.CreateAsync("signed-in-thread", Cancel);

        var answer = await host.Get<RequestHumanTool>().AskAsync(
            "signed-in-thread", new HumanRequest("(201) 555-0123", null, null, null, "What they want\n- A call"), Cancel);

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
            var url when url.EndsWith("/labels", StringComparison.Ordinal) => r.Method == "GET" ? "GET labels" : "labels " + r.Body,
            var url when url.EndsWith("/messages", StringComparison.Ordinal) => "messages note",
            var url when url.Contains("custom_attribute_definitions", StringComparison.Ordinal) => "custom_attribute_definitions",
            _ when JsonNode.Parse(r.Body)!.AsObject() is var body && !body.ContainsKey("custom_attributes")
                => $"contacts/20 {body.Single().Key}={body.Single().Value!.GetValue<string>()}",
            _ => "contacts/20 " + r.Body,
        })];

    private static string IdentityOf(string? token)
        => token switch
        {
            BotToken => "bot",
            ServiceToken => "service",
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
