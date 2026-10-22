using AgentCore.Application.Conversation;
using AgentCore.Application.Conversation.Memory;
using AgentCore.Application.Ports;

using HubCore.Builder;
using HubCore.TestKit;
using HubCore.TestKit.Fakes;

using Microsoft.Extensions.Caching.Hybrid;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;

namespace HubCore.Tests.Desk;

/// <summary>
/// The Hub features wired as a host wires them, over a replaying Chatwoot, so a test also proves which identity each call
/// acts as. Settings are those of <see cref="TestDesk"/> with the Chat inbox 2 and the Phone inbox 1, the inbox of the saved replies.
/// </summary>
internal sealed class TestDeskHost : IAsyncDisposable, IDisposable
{
    private readonly ServiceProvider _provider;
    private readonly AsyncServiceScope _scope;

    private TestDeskHost(ServiceProvider provider)
    {
        _provider = provider;
        _scope = provider.CreateAsyncScope();
    }

    /// <summary>The AgentCore conversations the features read and write.</summary>
    public IConversations Conversations => Get<IConversations>();

    /// <summary>Starts a host.</summary>
    /// <param name="wire">The Chatwoot every client talks to.</param>
    /// <param name="features">Adds the features under test.</param>
    /// <param name="now">The clock, or <see langword="null"/> for the system's.</param>
    /// <param name="phone">The Phone System, or <see langword="null"/> for none.</param>
    /// <param name="settings">Settings on top of the defaults.</param>
    /// <param name="cache">The cache registered before the features, or <see langword="null"/> for a test cache.</param>
    public static TestDeskHost Start(
        HttpMessageHandler wire,
        Action<IHubCoreBuilder> features,
        DateTimeOffset? now = null,
        IPhoneSystem? phone = null,
        IReadOnlyDictionary<string, string?>? settings = null,
        HybridCache? cache = null)
    {
        var all = new Dictionary<string, string?>
        {
            ["Chatwoot:BaseUrl"] = "http://chatwoot.test/",
            ["Chatwoot:AccountId"] = "2",
            ["Chatwoot:Bot:ApiAccessToken"] = TestDesk.BotToken,
            ["Chatwoot:Service:ApiAccessToken"] = TestDesk.ServiceToken,
            ["Desk:InboxIdentifier"] = TestDesk.Inbox,
            ["Desk:InboxId"] = "2",
            ["Desk:PhoneInboxId"] = "1",
        };

        foreach (var (key, value) in settings ?? new Dictionary<string, string?>())
        {
            all[key] = value;
        }

        var services = new ServiceCollection();
        services.AddLogging();
        services.AddSingleton(cache ?? TestHybridCache.Create());
        services.AddSingleton<IConversations>(new Conversations(new InMemoryConversationStore(), blobs: null));
        services.AddSingleton<TimeProvider>(now is { } fixedNow ? new TestTimeProvider(fixedNow) : TimeProvider.System);
        services.ConfigureHttpClientDefaults(client => client.ConfigurePrimaryHttpMessageHandler(() => wire));

        if (phone is not null)
        {
            services.AddSingleton(phone);
        }

        features(services.AddHubCore(new ConfigurationBuilder().AddInMemoryCollection(all).Build()));

        return new TestDeskHost(services.BuildServiceProvider());
    }

    /// <summary>Takes a service from the host's one scope.</summary>
    public T Get<T>()
        where T : notnull
        => _scope.ServiceProvider.GetRequiredService<T>();

    /// <summary>Takes a service from the host's one scope, or <see langword="null"/> when none is registered.</summary>
    public T? GetOrDefault<T>()
        where T : class
        => _scope.ServiceProvider.GetService<T>();

    /// <summary>Disposes the host.</summary>
    public void Dispose() => DisposeAsync().AsTask().GetAwaiter().GetResult();

    /// <inheritdoc />
    public async ValueTask DisposeAsync()
    {
        await _scope.DisposeAsync();
        await _provider.DisposeAsync();
    }
}
