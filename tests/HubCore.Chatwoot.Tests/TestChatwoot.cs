using System.Text.Json.Nodes;

using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Chatwoot.Tests;

/// <summary>The client every test talks through, and the checks on what it sent.</summary>
internal static class TestChatwoot
{
    public const string Account = "http://chatwoot.test/api/v1/accounts/2";

    public const string Platform = "http://chatwoot.test/platform/api/v1";

    public const string Public = "http://chatwoot.test/public/api/v1";

    public const string ApiToken = "api-token";

    public const string PlatformToken = "platform-token";

    public static CancellationToken Cancel => TestContext.Current.CancellationToken;

    public static ChatwootClient Client(HttpMessageHandler wire) => new(new HttpClient(wire), Options.Create(new ChatwootOptions
    {
        BaseUrl = "http://chatwoot.test/",
        AccountId = 2,
        ApiAccessToken = ApiToken,
        PlatformToken = PlatformToken,
    }));

    /// <summary>Compares JSON by value, so escaping and spacing do not count.</summary>
    public static void AssertJson(string expected, string actual)
        => Assert.True(
            JsonNode.DeepEquals(JsonNode.Parse(expected), JsonNode.Parse(actual)),
            $"Expected {expected}{Environment.NewLine}but sent {actual}");
}
