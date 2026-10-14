using System.Net;
using System.Text.Json.Nodes;

using HubCore.Chatwoot;
using HubCore.TestKit;

using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Tests.Desk;

/// <summary>The Desk classes at the wire: a client that talks to a replaying Chatwoot, and the checks on what it sent.</summary>
internal static class TestDesk
{
    public const string Account = "http://chatwoot.test/api/v1/accounts/2";

    public const string Inbox = "inbox-key";

    public const string BotToken = "bot-token";

    public const string ServiceToken = "service-token";

    /// <summary>The settings a host that adds the Desk needs, with <paramref name="more"/> on top.</summary>
    public static Dictionary<string, string?> Settings(IReadOnlyDictionary<string, string?>? more = null)
    {
        var settings = new Dictionary<string, string?>
        {
            ["Chatwoot:BaseUrl"] = "http://chatwoot.test/",
            ["Chatwoot:AccountId"] = "2",
            ["Chatwoot:Bot:ApiAccessToken"] = BotToken,
            ["Chatwoot:Service:ApiAccessToken"] = ServiceToken,
            ["Desk:InboxIdentifier"] = Inbox,
        };

        foreach (var (key, value) in more ?? new Dictionary<string, string?>())
        {
            settings[key] = value;
        }

        return settings;
    }

    public static CancellationToken Cancel => TestContext.Current.CancellationToken;

    /// <summary>Replays saved replies from <c>Desk/Payloads</c>.</summary>
    public static ReplayingHandler Replay(params string?[] payloads) => new(payloads) { Folder = "Desk" };

    /// <summary>Replays one saved reply (or none) with a status.</summary>
    public static ReplayingHandler ReplayWithStatus(string? payload, HttpStatusCode status) => new(payload, status) { Folder = "Desk" };

    /// <summary>A client with the given token, talking to <paramref name="wire"/>.</summary>
    public static ChatwootClient Client(HttpMessageHandler wire, string token = BotToken)
        => new(new HttpClient(wire), Options.Create(new ChatwootOptions
        {
            BaseUrl = "http://chatwoot.test/",
            AccountId = 2,
            ApiAccessToken = token,
        }));

    /// <summary>Compares JSON by value, so escaping and spacing do not count.</summary>
    public static void AssertJson(string expected, string actual)
        => Assert.True(
            JsonNode.DeepEquals(JsonNode.Parse(expected), JsonNode.Parse(actual)),
            $"Expected {expected}{Environment.NewLine}but sent {actual}");
}
