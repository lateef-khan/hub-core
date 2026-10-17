using Microsoft.Extensions.Options;

using Xunit;

namespace HubCore.Frappe.Tests;

/// <summary>The client every test talks through.</summary>
internal static class TestFrappe
{
    public const string Api = "https://erp.example.test/api";

    public const string Token = "token key-1:secret-1";

    public static CancellationToken Cancel => TestContext.Current.CancellationToken;

    public static FrappeClient Client(HttpMessageHandler wire)
        => new(
            new HttpClient(wire),
            Options.Create(new FrappeOptions
            {
                BaseUrl = "https://erp.example.test/",
                ApiKey = "key-1",
                ApiSecret = "secret-1",
            }));
}
