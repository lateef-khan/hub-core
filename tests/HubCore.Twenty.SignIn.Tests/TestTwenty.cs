using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Twenty.SignIn.Tests;

/// <summary>The client every test talks through.</summary>
internal static class TestTwenty
{
    public const string Auth = "https://crm.example.test/auth/hub";

    public const string Secret = "hub-secret";

    public static CancellationToken Cancel => TestContext.Current.CancellationToken;

    public static TwentyHubClient Client(HttpMessageHandler wire)
        => new(
            new HttpClient(wire),
            Options.Create(new TwentyHubOptions { BaseUrl = "https://crm.example.test/", HubSecret = Secret }));
}
