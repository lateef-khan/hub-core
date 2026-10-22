using AgentCore.Application.Blobs;
using AgentCore.Application.Conversation;
using AgentCore.Application.Conversation.Memory;
using AgentCore.Application.Ports;
using AgentCore.Application.Transcript;

using Microsoft.AspNetCore.Builder;
using Microsoft.Extensions.AI;
using Microsoft.Extensions.Configuration;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using HubCore.TestKit.Fakes;
using HubCore.Threads;

using Xunit;

namespace HubCore.Tests.Threads;

/// <summary>The host, the store and the two callers one test needs.</summary>
internal sealed class ThreadWorld : IAsyncDisposable
{
    public const string Threads = "/v1/threads";

    public const string OwnerSubject = "user_owner";
    public const string StrangerSubject = "user_stranger";

    private readonly IHost _host;

    private ThreadWorld(IHost host, Conversations store, InMemoryBlobStore blobs)
    {
        _host = host;
        Feedback = host.Services.GetService<IAnswerFeedbackStore>() as InMemoryAnswerFeedbackStore;
        Store = store;
        Words = store;
        Blobs = blobs;
        Owner = new ThreadCaller(host.GetTestClient(), ThreadTestHost.PersonHeader(OwnerSubject));
        Stranger = new ThreadCaller(host.GetTestClient(), ThreadTestHost.PersonHeader(StrangerSubject));
        Anonymous = new ThreadCaller(host.GetTestClient(), who: null);
        Visitor = new ThreadCaller(host.GetTestClient(), ThreadTestHost.VisitorHeader("a-visitor-key"));
    }

    /// <summary>The answer feedback store behind the routes, or <see langword="null"/> when the world was started without one.</summary>
    public InMemoryAnswerFeedbackStore? Feedback { get; }

    public ThreadCaller Owner { get; }

    public ThreadCaller Stranger { get; }

    public ThreadCaller Anonymous { get; }

    public ThreadCaller Visitor { get; }

    /// <summary>The store behind the routes, so a test can put words in a thread.</summary>
    public IConversations Store { get; }

    /// <summary>The same store as the turn loop sees it, so a test can file words under a turn.</summary>
    public IConversationStore Words { get; }

    public InMemoryBlobStore Blobs { get; }

    public static async Task<ThreadWorld> StartAsync(bool withFeedback = false)
    {
        InMemoryBlobStore blobs = new();
        Conversations store = new(new InMemoryConversationStore(), blobs);

        var host = await ThreadTestHost.StartAsync(
            services =>
            {
                var hub = services.AddHubCore(new ConfigurationBuilder().Build()).AddThreads();

                if (withFeedback)
                {
                    hub.UseAnswerFeedbackStore<InMemoryAnswerFeedbackStore>(ServiceLifetime.Singleton);
                }

                services.AddSingleton<IEntryAgentPicker>(new FakeEntryAgentPicker("main"));
                services.AddSingleton<IConversations>(store);
                services.AddSingleton<IConversationTitler>(new SpellingTitler(store));

            },
            app =>
            {
                app.UseAuthentication();
                app.UseRouting();
                app.UseEndpoints(endpoints => endpoints.MapHubCore());
            });

        return new ThreadWorld(host, store, blobs);
    }

    /// <summary>Writes one finished turn into store 1, the way a real turn would.</summary>
    public async ValueTask SayAsync(string remoteId, string said, string heard)
    {
        await Store.AppendMessageAsync(remoteId, new ChatMessage(ChatRole.User, said), TestContext.Current.CancellationToken);
        await Store.AppendMessageAsync(remoteId, new ChatMessage(ChatRole.Assistant, heard), TestContext.Current.CancellationToken);
    }

    /// <summary>Writes one finished turn into store 1 under the turn index the turn loop would give it.</summary>
    public async ValueTask TurnAsync(string remoteId, int turn, string said, string heard)
    {
        await Words.AppendAsync(
            remoteId,
            [
                new ConversationMessageDraft(turn, new ChatMessage(ChatRole.User, said), $"{remoteId}-{turn}-q"),
                new ConversationMessageDraft(turn, new ChatMessage(ChatRole.Assistant, heard), $"{remoteId}-{turn}-a"),
            ],
            cancellationToken: TestContext.Current.CancellationToken);
    }

    public async ValueTask DisposeAsync()
    {
        await _host.StopAsync(TestContext.Current.CancellationToken);
        _host.Dispose();
    }
}
