using System.Net;
using System.Net.Http.Json;
using AgentCore.Application.Conversation;
using AgentCore.Application.Conversation.Memory;
using AgentCore.Application.Ports;

using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Http;
using Microsoft.AspNetCore.TestHost;
using Microsoft.Extensions.Configuration;
using Microsoft.Extensions.DependencyInjection;
using Microsoft.Extensions.Hosting;

using HubCore.Threads;

using Xunit;

namespace HubCore.Tests.Threads;

/// <summary>
/// The door in front of the Responses endpoint: a turn may name only a thread the caller owns.
/// </summary>
public sealed class ThreadSessionTests
{
    private const string Responses = "/v1/chat/responses";
    private const string PublicResponses = "/v1/public/main/responses";

    [Fact]
    public async Task ATurnThatNamesNoThreadIsLetThrough()
    {
        await using var world = await World.StartAsync();

        var response = await world.PostAsync(World.OwnerCaller, thread: null);

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
    }

    [Fact]
    public async Task AnOwnedThreadIsLetThrough()
    {
        await using var world = await World.StartAsync();
        var remoteId = await world.MakeThreadAsync(World.OwnerKey);

        var response = await world.PostAsync(World.OwnerCaller, remoteId);

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
    }

    [Fact]
    public async Task SomebodyElsesThreadIsRefused()
    {
        await using var world = await World.StartAsync();
        var remoteId = await world.MakeThreadAsync(World.OwnerKey);

        var response = await world.PostAsync(World.StrangerCaller, remoteId);

        // Without this the endpoint would happily continue the owner's conversation for
        // anybody who names its id.
        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task AnOwnedThreadIdDoesNotCoverSomebodyElsesConversation()
    {
        await using var world = await World.StartAsync();
        var ownersThread = await world.MakeThreadAsync(World.OwnerKey);
        var strangersThread = await world.MakeThreadAsync(ThreadOwnerKey.Prefix + World.StrangerSubject);

        // The Responses endpoint runs on the conversation and ignores threadId.
        var response = await world.PostAsync(World.StrangerCaller, ownersThread, threadId: strangersThread);

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task AThreadNobodyHasIsRefused()
    {
        await using var world = await World.StartAsync();

        var response = await world.PostAsync(World.OwnerCaller, "no-such-thread");

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
    }

    [Fact]
    public async Task TheWidgetsOwnRouteIsNotTouched()
    {
        await using var world = await World.StartAsync();

        // Nobody behind the public bubble is signed in, so there is no principal to check a claim
        // against. Guarding that route would close it to everyone.
        var response = await world.PostPublicAsync(conversation: "anything at all");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
    }

    private sealed class World : IAsyncDisposable
    {
        public const string OwnerSubject = "user_owner";
        public const string OwnerKey = ThreadOwnerKey.Prefix + OwnerSubject;
        public const string StrangerSubject = "user_stranger";

        private readonly IHost _host;
        private readonly InMemoryConversationStore _store;

        private World(IHost host, InMemoryConversationStore store)
        {
            _host = host;
            _store = store;
            Client = host.GetTestClient();
        }

        public HttpClient Client { get; }

        public static string OwnerCaller => ThreadTestHost.PersonHeader(OwnerSubject);

        public static string StrangerCaller => ThreadTestHost.PersonHeader(StrangerSubject);

        public async Task<string> MakeThreadAsync(string ownerKey)
        {
            var conversationId = Guid.NewGuid().ToString("N");

            await _store.CreateAsync(conversationId, TestContext.Current.CancellationToken);
            await _store.SetCustomAsync(
                conversationId, ThreadEnvelope.Build(ownerKey, app: null), TestContext.Current.CancellationToken);

            return conversationId;
        }

        public Task<HttpResponseMessage> PostAsync(string? caller, string? thread, string? threadId = null)
        {
            var request = new HttpRequestMessage(HttpMethod.Post, Responses);

            if (caller is not null)
            {
                request.Headers.TryAddWithoutValidation(ThreadTestHost.CallerHeader, caller);
            }

            // A Responses turn names its thread in the body.
            request.Content = JsonContent.Create(new
            {
                input = "hello",
                stream = false,
                conversation = thread,
                threadId,
            });

            return Client.SendAsync(request, TestContext.Current.CancellationToken);
        }

        public Task<HttpResponseMessage> PostPublicAsync(string? conversation)
        {
            var request = new HttpRequestMessage(HttpMethod.Post, PublicResponses);

            request.Content = JsonContent.Create(new
            {
                input = "hello",
                stream = false,
                conversation,
            });

            return Client.SendAsync(request, TestContext.Current.CancellationToken);
        }

        public static async Task<World> StartAsync()
        {
            InMemoryConversationStore store = new();

            var host = await ThreadTestHost.StartAsync(
                services =>
                {
                    services.AddHubCore(new ConfigurationBuilder().Build());
                    services.AddSingleton<IConversations>(new Conversations(store, blobs: null));
                },
                app =>
                {
                    app.UseAuthentication();
                    app.UseThreadSessions(Responses);
                    app.UseRouting();
                    app.UseEndpoints(endpoints =>
                    {
                        endpoints.MapPost(Responses, () => Results.Ok("ran"));
                        endpoints.MapPost(PublicResponses, () => Results.Ok("ran"));
                    });
                });

            return new World(host, store);
        }

        public async ValueTask DisposeAsync()
        {
            await _host.StopAsync(TestContext.Current.CancellationToken);
            _host.Dispose();
        }
    }
}
