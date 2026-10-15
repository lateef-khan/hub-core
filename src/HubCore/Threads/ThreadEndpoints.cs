using System.Text;
using System.Text.Json;

using AgentCore.Application.Conversation;
using AgentCore.Application.Ports;
using Microsoft.Extensions.AI;

namespace HubCore.Threads;

/// <summary>
/// The thread list, as REST over <see cref="IConversations"/>.
/// </summary>
internal static class ThreadEndpointRouteBuilderExtensions
{
    /// <summary>How many threads a page holds when the caller asks for no size.</summary>
    public const int DefaultPageSize = 30;

    /// <summary>The largest page this host will build, whatever a caller asks for.</summary>
    public const int MaxPageSize = 100;

    /// <summary>What the owner's claim on a conversation is called in <c>conversation_principal</c>.</summary>
    public const string OwnerRole = "owner";

    internal const string One = $"{HubRoutes.ThreadsPattern}/{{remoteId}}";

    /// <summary>Maps the thread list on <see cref="HubRoutes.ThreadsPattern"/>.</summary>
    /// <param name="endpoints">The route builder of the host.</param>
    /// <returns>The same builder.</returns>
    public static IEndpointRouteBuilder MapThreads(this IEndpointRouteBuilder endpoints)
    {
        ArgumentNullException.ThrowIfNull(endpoints);

        endpoints.MapGet(HubRoutes.ThreadsPattern, ListAsync)
            .Describe("listThreads")
            .Produces<ThreadPage>()
            .ProducesProblem(StatusCodes.Status400BadRequest);

        endpoints.MapPost(HubRoutes.ThreadsPattern, CreateAsync)
            .Describe("createThread")
            .Produces<ThreadCreated>(StatusCodes.Status201Created);

        endpoints.MapGet(One, FetchAsync)
            .Describe("getThread")
            .Produces<ThreadSummary>()
            .Produces(StatusCodes.Status404NotFound);

        // Left out of the document on purpose. This route answers with a text stream the browser
        // reads a piece at a time; a generated client would parse one whole body and hand back a
        // string, which is the one thing the caller must not do. See threads-api.ts.
        endpoints.MapPost($"{One}/title", TitleAsync)
            .ExcludeFromDescription();

        endpoints.MapPatch(One, AmendAsync)
            .Describe("updateThread")
            .Produces(StatusCodes.Status204NoContent)
            .ProducesProblem(StatusCodes.Status400BadRequest)
            .Produces(StatusCodes.Status404NotFound);

        endpoints.MapDelete(One, DeleteAsync)
            .Describe("deleteThread")
            .Produces(StatusCodes.Status204NoContent)
            .Produces(StatusCodes.Status404NotFound);

        return endpoints;
    }

    /// <summary>
    /// Names one route in the OpenAPI document, and declares the 401 every route here can answer.
    /// </summary>
    /// <param name="route">The route just mapped.</param>
    /// <param name="operationId">
    /// The name the generated client's function takes. Chosen here rather than derived, because a
    /// derived name changes whenever the path does and every call site breaks with it.
    /// </param>
    /// <returns>The same builder.</returns>
    internal static RouteHandlerBuilder Describe(this RouteHandlerBuilder route, string operationId)
        => route
            .WithName(operationId)
            .WithTags("Threads")
            .Produces(StatusCodes.Status401Unauthorized);

    /// <summary>Runs a route body for the caller behind the request, or refuses it.</summary>
    /// <param name="http">The request, carrying whoever the token named.</param>
    /// <param name="body">The route, given the caller's key.</param>
    /// <returns>What the route answered, or 401 when there is no caller.</returns>
    private static async Task<IResult> ForCallerAsync(HttpContext http, Func<string, Task<IResult>> body)
        => ThreadOwnerKey.Of(http.RequestServices, http.User) is { } key
            ? await body(key).ConfigureAwait(false)
            : TypedResults.Unauthorized();

    /// <summary>Runs a route body against a thread the caller owns, or refuses the request.</summary>
    /// <param name="http">The request, carrying whoever the token named.</param>
    /// <param name="conversations">The store the row is read from.</param>
    /// <param name="remoteId">The call the path named, which may be anything at all.</param>
    /// <param name="body">The route, given the caller's key and the row.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>What the route answered, 401 when there is no caller, or 404 otherwise.</returns>
    internal static Task<IResult> ForOwnedAsync(
        HttpContext http,
        IConversations conversations,
        string remoteId,
        Func<string, ConversationRecord, Task<IResult>> body,
        CancellationToken cancellationToken)
        => ForCallerAsync(http, async key
            => await ThreadOwnership.ReadAsync(conversations, remoteId, key, cancellationToken).ConfigureAwait(false)
                is { } record
                ? await body(key, record).ConfigureAwait(false)
                : TypedResults.NotFound());

    /// <summary>One page of the caller's own threads.</summary>
    private static Task<IResult> ListAsync(
        HttpContext http,
        IConversations conversations,
        string? after,
        int? limit,
        string? status,
        CancellationToken cancellationToken)
        => ForCallerAsync(http, async key =>
        {
            ConversationStatus? narrowed = null;

            if (status is not null)
            {
                if (!ThreadSummary.TryReadStatus(status, out var read))
                {
                    return Refuse($"'{status}' is not a status. Send 'regular', 'archived', or nothing at all.");
                }

                narrowed = read;
            }

            var page = await conversations
                .ListAsync(key, after, Math.Clamp(limit ?? DefaultPageSize, 1, MaxPageSize), narrowed, cancellationToken)
                .ConfigureAwait(false);

            return TypedResults.Ok(new ThreadPage([.. page.Conversations.Select(ThreadSummary.Of)], page.NextCursor));
        });

    /// <summary>Makes a thread, and gives the caller the only claim on it.</summary>
    private static Task<IResult> CreateAsync(
        HttpContext http,
        IConversations conversations,
        CancellationToken cancellationToken)
        => ForCallerAsync(http, async key =>
        {
            var conversationId = Guid.NewGuid().ToString("N");

            await conversations.CreateAsync(conversationId, cancellationToken).ConfigureAwait(false);
            await conversations.SetCustomAsync(conversationId, ThreadEnvelope.Build(key, app: null), cancellationToken).ConfigureAwait(false);
            await conversations.AttachPrincipalAsync(conversationId, key, OwnerRole, cancellationToken).ConfigureAwait(false);

            return TypedResults.Created($"{HubRoutes.ThreadsPattern}/{conversationId}", new ThreadCreated(conversationId, ExternalId: null));
        });

    /// <summary>One thread, when it is the caller's.</summary>
    private static Task<IResult> FetchAsync(
        HttpContext http,
        IConversations conversations,
        string remoteId,
        CancellationToken cancellationToken)
        => ForOwnedAsync(http, conversations, remoteId, (_, record)
            => Task.FromResult<IResult>(TypedResults.Ok(ThreadSummary.Of(record))),
            cancellationToken);

    /// <summary>Names one thread from the words the browser sent.</summary>
    /// <remarks>
    /// The words come up in the body rather than out of the conversation store, because a browser asks for
    /// a name the moment the first message appears and AgentCore writes a turn only once it has
    /// finished. Reading the store here would read an empty conversation and answer nothing. It is also the
    /// shape assistant-ui's own adapters use, which is what keeps the browser side a plain fetch.
    /// </remarks>
    private static Task<IResult> TitleAsync(
        HttpContext http,
        IConversations conversations,
        IConversationTitler titler,
        string remoteId,
        JsonElement? body,
        CancellationToken cancellationToken)
        => ForOwnedAsync(http, conversations, remoteId, (_, _) =>
        {
            if (WordsOf(body) is not { } words)
            {
                return Task.FromResult<IResult>(
                    Refuse("messages must be an array of objects, each with string content."));
            }

            return Task.FromResult<IResult>(TypedResults.Stream(
                async stream =>
                {
                    await foreach (var piece in titler
                        .GenerateFromAsync(remoteId, words, cancellationToken)
                        .ConfigureAwait(false))
                    {
                        await stream.WriteAsync(Encoding.UTF8.GetBytes(piece), cancellationToken).ConfigureAwait(false);
                        await stream.FlushAsync(cancellationToken).ConfigureAwait(false);
                    }
                },
                "text/plain; charset=utf-8"));
        },
            cancellationToken);

    /// <summary>Reads the messages to name out of a title request.</summary>
    /// <param name="body">What the browser sent, which may be nothing and may be anything at all.</param>
    /// <returns>
    /// The messages, empty when the browser sent none, or <see langword="null"/> when the body is
    /// not a conversation and the request has to be refused.
    /// </returns>
    private static List<ChatMessage>? WordsOf(JsonElement? body)
    {
        if (body is not { } sent)
        {
            return [];
        }

        if (sent.ValueKind != JsonValueKind.Object
            || !sent.TryGetProperty("messages", out var messages)
            || messages.ValueKind != JsonValueKind.Array)
        {
            return null;
        }

        List<ChatMessage> said = [];

        foreach (var message in messages.EnumerateArray())
        {
            if (message.ValueKind != JsonValueKind.Object
                || !message.TryGetProperty("content", out var content)
                || content.ValueKind != JsonValueKind.String)
            {
                return null;
            }

            said.Add(new ChatMessage(RoleOf(message), content.GetString() ?? string.Empty));
        }

        return said;
    }

    /// <summary>Reads one message's role, which the browser may not have sent.</summary>
    /// <param name="message">One entry of the request's <c>messages</c> array.</param>
    /// <returns>The role it named, or <see cref="ChatRole.User"/> when it named none this host knows.</returns>
    private static ChatRole RoleOf(JsonElement message)
        => message.TryGetProperty("role", out var role) && role.ValueKind == JsonValueKind.String
            ? role.GetString() switch
            {
                "assistant" => ChatRole.Assistant,
                "system" => ChatRole.System,
                "tool" => ChatRole.Tool,
                _ => ChatRole.User,
            }
            : ChatRole.User;

    /// <summary>Renames, archives, or rewrites the consumer-owned fields of one thread.</summary>
    private static Task<IResult> AmendAsync(
        HttpContext http,
        IConversations conversations,
        string remoteId,
        JsonElement body,
        CancellationToken cancellationToken)
        => ForOwnedAsync(http, conversations, remoteId, async (key, _) =>
        {
            if (body.ValueKind != JsonValueKind.Object)
            {
                return Refuse("the body must be a JSON object.");
            }

            string? title = null;
            ConversationStatus? status = null;
            (bool Given, JsonElement? Value) custom = (false, null);

            if (body.TryGetProperty("title", out var titleValue))
            {
                if (titleValue.ValueKind != JsonValueKind.String)
                {
                    return Refuse("title must be a string.");
                }

                title = titleValue.GetString();
            }

            if (body.TryGetProperty("status", out var statusValue))
            {
                if (statusValue.ValueKind != JsonValueKind.String
                    || !ThreadSummary.TryReadStatus(statusValue.GetString(), out var read))
                {
                    return Refuse("status must be 'regular' or 'archived'.");
                }

                status = read;
            }

            if (body.TryGetProperty("custom", out var customValue))
            {
                custom = customValue.ValueKind switch
                {
                    JsonValueKind.Object => (true, customValue),
                    JsonValueKind.Null => (true, null),
                    _ => (false, null),
                };

                if (!custom.Given)
                {
                    return Refuse("custom must be a JSON object, or null to clear it.");
                }
            }

            if (title is not null)
            {
                await conversations.RenameAsync(remoteId, title, cancellationToken).ConfigureAwait(false);
            }

            if (status is { } moved)
            {
                await conversations.SetStatusAsync(remoteId, moved, cancellationToken).ConfigureAwait(false);
            }

            if (custom.Given)
            {
                // The owner is rewritten with it, because this column holds both and the store replaces
                // the whole value. Reading it from the token rather than from the row is deliberate:
                // ownership was already proved above, and re-using the proved key means a row whose
                // owner field were ever lost cannot be silently handed to whoever writes next.
                await conversations
                    .SetCustomAsync(remoteId, ThreadEnvelope.Build(key, custom.Value), cancellationToken)
                    .ConfigureAwait(false);
            }

            return TypedResults.NoContent();
        },
            cancellationToken);

    /// <summary>Erases one thread and every word of it.</summary>
    private static Task<IResult> DeleteAsync(
        HttpContext http,
        IConversations conversations,
        string remoteId,
        CancellationToken cancellationToken)
        => ForOwnedAsync(http, conversations, remoteId, async (_, _) =>
        {
            await conversations.DeleteAsync(remoteId, cancellationToken).ConfigureAwait(false);

            return TypedResults.NoContent();
        },
            cancellationToken);

    private static Microsoft.AspNetCore.Http.HttpResults.ProblemHttpResult Refuse(string detail)
        => TypedResults.Problem(detail, statusCode: StatusCodes.Status400BadRequest, title: "The request cannot be read.");
}
