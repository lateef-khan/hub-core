using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.ErpNext.Tests;

/// <summary>The client every test talks through.</summary>
internal static class TestErpNext
{
    public const string Api = "https://erp.example.test/api";

    public const string Secret = "hub-secret-of-at-least-32-bytes-long";

    public const string Token = "token key-1:secret-1";

    public static CancellationToken Cancel => TestContext.Current.CancellationToken;

    public static ErpNextClient Client(HttpMessageHandler wire, string? publicUrl = null, TimeProvider? clock = null)
        => new(
            new HttpClient(wire),
            Options.Create(new ErpNextOptions
            {
                BaseUrl = "https://erp.example.test/",
                PublicUrl = publicUrl,
                ApiKey = "key-1",
                ApiSecret = "secret-1",
                HubSecret = Secret,
            }),
            clock);
}
