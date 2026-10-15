using System.Net;

using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Hosting;

using Xunit;

namespace HubCore.Tests.PublicChat;

/// <summary>
/// The public route carries <c>{entry}</c> because AgentCore reads the entry off the URL, but a
/// stranger may reach only the one entry this host serves.
/// </summary>
public sealed class PublicChatEntryTests
{
    [Theory]
    [InlineData("/v1/public/staff/agui")]
    [InlineData("/v1/public/other/agui")]
    public async Task RefusesEveryOtherEntry(string route)
    {
        using var host = await StartAsync();

        var response = await host.GetTestClient().PostAsync(route, content: null, TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task LetsTheOneEntryThrough()
    {
        using var host = await StartAsync();

        var response = await host.GetTestClient()
            .PostAsync("/v1/public/main/agui", content: null, TestContext.Current.CancellationToken);

        Assert.NotEqual(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task TheEntryIsTheOneTheOptionNames()
    {
        using var host = await StartAsync(entry: "support");
        var client = host.GetTestClient();

        var main = await client.PostAsync("/v1/public/main/agui", content: null, TestContext.Current.CancellationToken);
        var support = await client.PostAsync("/v1/public/support/agui", content: null, TestContext.Current.CancellationToken);

        Assert.Equal(HttpStatusCode.NotFound, main.StatusCode);
        Assert.NotEqual(HttpStatusCode.NotFound, support.StatusCode);
    }

    private static Task<IHost> StartAsync(string? entry = null)
        => PublicChatHost.StartAsync(entry is null ? new Dictionary<string, string?>() : new() { ["PublicChat:Entry"] = entry });
}
