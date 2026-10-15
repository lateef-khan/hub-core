using System.Net;

using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;
using HubCore.Desk;
using HubCore.TestKit;

using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Http.Resilience;

using Polly.Timeout;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

/// <summary>
/// Hub Core retries a safe call on the Desk's clients, and never an unsafe one: a POST that timed out may already have
/// posted its message, and a second try would post it twice.
/// </summary>
public sealed class DeskRetryTests
{
    [Fact]
    public async Task AGetThatFailsWithA503IsTriedAgainAndSucceeds()
    {
        var wire = new ReplayingHandler([(null, HttpStatusCode.ServiceUnavailable), ("conversation_shown", HttpStatusCode.OK)]) { Folder = "Desk" };
        using var host = await StartAsync(wire);

        var conversation = await BotClient(host).Conversations.GetAsync(18, Cancel);

        Assert.Equal(18, conversation.Id);
        Assert.Equal(["GET", "GET"], wire.Requests.Select(r => r.Method));
    }

    [Fact]
    public async Task APostThatFailsWithA503IsNotTriedAgain()
    {
        var wire = new ReplayingHandler([(null, HttpStatusCode.ServiceUnavailable), ("message_created", HttpStatusCode.OK)]) { Folder = "Desk" };
        using var host = await StartAsync(wire);

        var failure = await Assert.ThrowsAsync<ChatwootApiException>(
            () => BotClient(host).Messages.CreateAsync(18, new CreateMessageRequest { Content = "hello" }, Cancel));

        Assert.Equal(HttpStatusCode.ServiceUnavailable, failure.StatusCode);
        Assert.Equal("POST", Assert.Single(wire.Requests).Method);
    }

    [Fact]
    public async Task ACallThatTimesOutThrowsAnHttpRequestExceptionWithTheTimeoutInside()
    {
        using var host = await StartAsync(new NeverAnswers(), ShortTimeouts);

        var failure = await Assert.ThrowsAsync<HttpRequestException>(() => BotClient(host).Conversations.GetAsync(18, Cancel));

        Assert.IsType<TimeoutRejectedException>(failure.InnerException);
    }

    [Fact]
    public async Task ACallTheCallerCancelsStaysACancellation()
    {
        using var host = await StartAsync(new NeverAnswers(), ShortTimeouts);
        using var caller = new CancellationTokenSource(TimeSpan.FromMilliseconds(50));

        await Assert.ThrowsAnyAsync<OperationCanceledException>(() => BotClient(host).Conversations.GetAsync(18, caller.Token));
    }

    private static void ShortTimeouts(HttpStandardResilienceOptions options)
    {
        options.Retry.MaxRetryAttempts = 1;
        options.AttemptTimeout.Timeout = TimeSpan.FromMilliseconds(100);
        options.TotalRequestTimeout.Timeout = TimeSpan.FromMilliseconds(500);
        options.CircuitBreaker.SamplingDuration = TimeSpan.FromSeconds(1);
    }

    private sealed class NeverAnswers : HttpMessageHandler
    {
        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken cancellationToken)
        {
            await Task.Delay(Timeout.Infinite, cancellationToken);

            throw new InvalidOperationException("Unreachable.");
        }
    }

    private static ChatwootClient BotClient(IHost host) => host.Services.GetRequiredKeyedService<ChatwootClient>(DeskIdentities.Bot);

    private static async Task<IHost> StartAsync(HttpMessageHandler wire, Action<HttpStandardResilienceOptions>? tune = null)
        => await new HostBuilder()
            .ConfigureServices(services =>
            {
                services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(Settings()).Build()).AddDesk();
                services.ConfigureHttpClientDefaults(client => client.ConfigurePrimaryHttpMessageHandler(() => wire));

                // Retries wait seconds by default; these tests wait for none.
                services.Configure<HttpStandardResilienceOptions>("HubCore.Chatwoot:bot-standard", options =>
                {
                    options.Retry.Delay = TimeSpan.Zero;
                    tune?.Invoke(options);
                });
            })
            .StartAsync(Cancel);
}
