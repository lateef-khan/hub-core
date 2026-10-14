using System.Net;
using System.Net.Http.Json;
using System.Text.Json;

using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Hosting;

using Xunit;

namespace HubCore.Tests.PublicChat;

/// <summary>What the widget reads when it starts: where the Desk is and which inbox to talk to.</summary>
public sealed class WidgetSettingsTests
{
    private const string Route = "/v1/public/widget/settings";

    [Fact]
    public async Task GivesTheDesksAddressAndTheInboxIdentifier()
    {
        using var host = await StartAsync("https://desk.example.test", "inbox-key");

        var response = await host.GetTestClient().GetAsync(Route, TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);

        var settings = await response.Content.ReadFromJsonAsync<JsonElement>(TestContext.Current.CancellationToken);
        Assert.Equal("https://desk.example.test", settings.GetProperty("chatwootBaseUrl").GetString());
        Assert.Equal("inbox-key", settings.GetProperty("chatwootInboxIdentifier").GetString());
    }

    [Fact]
    public async Task IsUnavailableWhenTheHostHasNoDeskToSendTheWidgetTo()
    {
        using var host = await StartAsync(baseUrl: null, inboxIdentifier: null);

        var response = await host.GetTestClient().GetAsync(Route, TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.ServiceUnavailable, response.StatusCode);
    }

    private static Task<IHost> StartAsync(string? baseUrl, string? inboxIdentifier)
        => PublicChatHost.StartAsync(new Dictionary<string, string?>
        {
            ["Chatwoot:BaseUrl"] = baseUrl,
            ["Desk:InboxIdentifier"] = inboxIdentifier,
        });
}
