using AgentCore.Application.Configuration.Schema;
using AgentCore.Application.Ports;

using Microsoft.Extensions.AI;

namespace HubCore.TestKit;

/// <summary>
/// For a test that boots AgentCore only for its routes and hooks: the boot compiles every agent, so it needs a client
/// and a context window per model, but such a test never runs a turn.
/// </summary>
public sealed class NoModels : IChatClientFactory
{
    /// <inheritdoc />
    public IChatClient GetChatClient(ModelReference? model) => new NoModel();

    /// <inheritdoc />
    public int? GetContextWindow(ModelReference? model) => 128_000;

    private sealed class NoModel : IChatClient
    {
        public Task<ChatResponse> GetResponseAsync(IEnumerable<ChatMessage> messages, ChatOptions? options = null, CancellationToken cancellationToken = default)
            => throw new InvalidOperationException("this test runs no turn.");

        public IAsyncEnumerable<ChatResponseUpdate> GetStreamingResponseAsync(IEnumerable<ChatMessage> messages, ChatOptions? options = null, CancellationToken cancellationToken = default)
            => throw new InvalidOperationException("this test runs no turn.");

        public object? GetService(Type serviceType, object? serviceKey = null) => null;

        public void Dispose()
        {
        }
    }
}
