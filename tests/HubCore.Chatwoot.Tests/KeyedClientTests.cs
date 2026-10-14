using HubCore.TestKit;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Chatwoot.Tests.TestChatwoot;

namespace HubCore.Chatwoot.Tests;

/// <summary>Two keyed clients, each with its own identity, at the wire.</summary>
public sealed class KeyedClientTests
{
    [Fact]
    public async Task EachKeyedClientSendsItsOwnToken()
    {
        var botWire = new ReplayingHandler("teams") { Folder = "Chatwoot" };
        var serviceWire = new ReplayingHandler("teams") { Folder = "Chatwoot" };
        var services = new ServiceCollection();

        services.AddChatwootClient("bot", o => Identity(o, "bot-token")).ConfigurePrimaryHttpMessageHandler(() => botWire);
        services.AddChatwootClient("service", o => Identity(o, "service-token")).ConfigurePrimaryHttpMessageHandler(() => serviceWire);

        await using var provider = services.BuildServiceProvider();

        await provider.GetRequiredKeyedService<ChatwootClient>("bot").Teams.ListAsync(Cancel);
        await provider.GetRequiredKeyedService<ChatwootClient>("service").Teams.ListAsync(Cancel);

        var bot = Assert.Single(botWire.Requests);
        var service = Assert.Single(serviceWire.Requests);
        Assert.Equal(($"{Account}/teams", "bot-token"), (bot.Url, bot.Token));
        Assert.Equal(($"{Account}/teams", "service-token"), (service.Url, service.Token));
    }

    private static void Identity(ChatwootOptions options, string token)
    {
        options.BaseUrl = "http://chatwoot.test/";
        options.AccountId = 2;
        options.ApiAccessToken = token;
    }
}
