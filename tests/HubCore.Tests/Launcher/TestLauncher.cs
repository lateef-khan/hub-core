using HubCore.TestKit;

using Xunit;

namespace HubCore.Tests.Launcher;

/// <summary>The settings and the replaying Desk the Desk linking tests run against.</summary>
internal static class TestLauncher
{
    public const string Account = "http://chatwoot.test/api/v1/accounts/2";

    public const string Platform = "http://chatwoot.test/platform/api/v1";

    public const string AdminToken = "admin-token";

    public const string PlatformToken = "platform-token";

    public static CancellationToken Cancel => TestContext.Current.CancellationToken;

    /// <summary>Replays saved replies from <c>Launcher/Payloads</c>.</summary>
    public static ReplayingHandler Replay(params string?[] payloads) => new(payloads) { Folder = "Launcher" };

    /// <summary>Settings for Desk linking, with <paramref name="more"/> on top.</summary>
    public static Dictionary<string, string?> Settings(IReadOnlyDictionary<string, string?>? more = null)
    {
        var all = new Dictionary<string, string?>
        {
            ["Chatwoot:BaseUrl"] = "http://chatwoot.test/",
            ["Chatwoot:AccountId"] = "2",
            ["Chatwoot:Admin:ApiAccessToken"] = AdminToken,
            ["Chatwoot:Platform:PlatformToken"] = PlatformToken,
            ["Desk:InboxId"] = "1",
            ["Desk:PhoneInboxId"] = "3",
            ["Hub:DeskUrl"] = "http://desk.example.test",
        };

        foreach (var (key, value) in more ?? new Dictionary<string, string?>())
        {
            all[key] = value;
        }

        return all;
    }
}
