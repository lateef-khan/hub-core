using HubCore.Desk;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Options;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

/// <summary>What <c>AddDesk</c> reads from configuration: one shared Chatwoot, and a token for each identity.</summary>
public sealed class DeskWiringTests
{
    [Fact]
    public async Task EachIdentityActsWithItsOwnTokenAgainstTheSharedChatwoot()
    {
        var wire = Replay("conversation_shown", "phone_conversation_messages");
        using var host = await StartAsync(Settings(), wire);
        await using var scope = host.Services.CreateAsyncScope();

        await scope.ServiceProvider.GetRequiredService<DeskConversations>().GetAsync(18, Cancel);
        await scope.ServiceProvider.GetRequiredService<DeskNotes>().FindNewestAsync(31, "📞 probe", Cancel);

        Assert.Equal(
            [($"{Account}/conversations/18", BotToken), ($"{Account}/conversations/31/messages", ServiceToken)],
            wire.Requests.Select(r => (r.Url, r.Token)));
    }

    [Fact]
    public async Task AnIdentityWithNoTokenStopsTheHostAtStartup()
    {
        var settings = Settings();
        settings.Remove("Chatwoot:Service:ApiAccessToken");

        var failure = await Assert.ThrowsAsync<OptionsValidationException>(() => StartAsync(settings, Replay("conversation_shown")));

        Assert.Contains("ApiAccessToken", failure.Message, StringComparison.Ordinal);
    }

    // A token set on the shared section belongs to no identity: the bot must not post as whoever owns it.
    [Fact]
    public async Task ASharedTokenIsNeverAnIdentitysToken()
    {
        var settings = Settings();
        settings.Remove("Chatwoot:Bot:ApiAccessToken");
        settings["Chatwoot:ApiAccessToken"] = "shared-token";

        var failure = await Assert.ThrowsAsync<OptionsValidationException>(() => StartAsync(settings, Replay("conversation_shown")));

        Assert.Contains("ApiAccessToken", failure.Message, StringComparison.Ordinal);
    }

    [Fact]
    public async Task NoInboxIdentifierStopsTheHostAtStartup()
    {
        var settings = Settings();
        settings.Remove("Desk:InboxIdentifier");

        var failure = await Assert.ThrowsAsync<OptionsValidationException>(() => StartAsync(settings, Replay("conversation_shown")));

        Assert.Contains("Desk:InboxIdentifier", failure.Message, StringComparison.Ordinal);
    }

    private static Dictionary<string, string?> Settings() => new()
    {
        ["Chatwoot:BaseUrl"] = "http://chatwoot.test/",
        ["Chatwoot:AccountId"] = "2",
        ["Chatwoot:Bot:ApiAccessToken"] = BotToken,
        ["Chatwoot:Service:ApiAccessToken"] = ServiceToken,
        ["Desk:InboxIdentifier"] = Inbox,
    };

    private static async Task<IHost> StartAsync(Dictionary<string, string?> settings, HttpMessageHandler wire)
        => await new HostBuilder()
            .ConfigureServices(services =>
            {
                services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(settings).Build()).AddDesk();
                services.ConfigureHttpClientDefaults(client => client.ConfigurePrimaryHttpMessageHandler(() => wire));
            })
            .StartAsync(Cancel);
}
