using AgentCore.Application.Ports;

using HubCore.Threads;

using Microsoft.AspNetCore.Http.HttpResults;

namespace HubCore.Feedback;

/// <summary>The thumbs under an answer, as REST over <see cref="IAnswerFeedbackStore"/>.</summary>
internal static class FeedbackEndpoints
{
    internal const string Rated = $"{HubRoutes.ThreadsPattern}/{{remoteId}}/feedback";
    internal const string One = $"{Rated}/{{messageId}}";

    private const string Up = "up";
    private const string Down = "down";

    /// <summary>
    /// Maps the feedback routes, but only when the Implementation registered a store: with none there is nothing to
    /// keep a vote in, so the routes are not there and the chat shows no thumbs.
    /// </summary>
    /// <param name="endpoints">The route builder of the host.</param>
    /// <returns>The same builder.</returns>
    public static IEndpointRouteBuilder MapAnswerFeedback(this IEndpointRouteBuilder endpoints)
    {
        ArgumentNullException.ThrowIfNull(endpoints);

        // The store is usually scoped, which the root provider cannot hand out; asking whether it is there does not.
        if (!endpoints.ServiceProvider.GetRequiredService<IServiceProviderIsService>().IsService(typeof(IAnswerFeedbackStore)))
        {
            return endpoints;
        }

        endpoints.MapGet(HubRoutes.FeedbackPattern, () => TypedResults.Ok(FeedbackSettings.Limits))
            .Describe("getFeedbackSettings")
            .Produces<FeedbackSettings>();

        endpoints.MapGet(Rated, ListAsync)
            .Describe("listFeedback")
            .Produces<FeedbackVotes>()
            .Produces(StatusCodes.Status404NotFound);

        endpoints.MapPut(One, SaveAsync)
            .Describe("saveFeedback")
            .Produces(StatusCodes.Status204NoContent)
            .ProducesProblem(StatusCodes.Status400BadRequest)
            .Produces(StatusCodes.Status404NotFound);

        endpoints.MapDelete(One, ClearAsync)
            .Describe("clearFeedback")
            .Produces(StatusCodes.Status204NoContent)
            .Produces(StatusCodes.Status404NotFound);

        return endpoints;
    }

    private static RouteHandlerBuilder Describe(this RouteHandlerBuilder route, string operationId)
        => route
            .WithName(operationId)
            .WithTags("Feedback")
            .Produces(StatusCodes.Status401Unauthorized);

    /// <summary>The Person's own votes in one of their threads.</summary>
    private static Task<IResult> ListAsync(
        HttpContext http,
        IConversations conversations,
        IAnswerFeedbackStore store,
        string remoteId,
        CancellationToken cancellationToken)
        => ThreadEndpointRouteBuilderExtensions.ForOwnedAsync(http, conversations, remoteId, async (_, _) =>
        {
            var votes = await store.ListAsync(UserOf(http).Id, remoteId, cancellationToken).ConfigureAwait(false);

            return TypedResults.Ok(new FeedbackVotes([.. votes.Select(vote => new FeedbackVote(
                vote.MessageId,
                vote.Rating == AnswerRating.Up ? Up : Down,
                vote.Reasons,
                vote.Note))]));
        },
            cancellationToken);

    /// <summary>Keeps the Person's vote on one answer in one of their threads, in place of the one before.</summary>
    private static Task<IResult> SaveAsync(
        HttpContext http,
        IConversations conversations,
        IAnswerFeedbackStore store,
        string remoteId,
        string messageId,
        FeedbackBody body,
        CancellationToken cancellationToken)
        => ThreadEndpointRouteBuilderExtensions.ForOwnedAsync(http, conversations, remoteId, async (_, _) =>
        {
            if (Check(messageId, body) is { } refusal)
            {
                return Refuse(refusal);
            }

            await store.SaveAsync(
                new AnswerFeedback(
                    UserOf(http),
                    remoteId,
                    messageId,
                    body.Rating == Up ? AnswerRating.Up : AnswerRating.Down,
                    [.. (body.Reasons ?? []).Select(reason => reason.Trim())],
                    string.IsNullOrWhiteSpace(body.Note) ? null : body.Note.Trim(),
                    body.Question,
                    body.Answer,
                    [.. (body.Sources ?? []).Select(source => new AnswerSource(source.Title, string.IsNullOrWhiteSpace(source.Locator) ? null : source.Locator))]),
                cancellationToken).ConfigureAwait(false);

            return TypedResults.NoContent();
        },
            cancellationToken);

    /// <summary>Takes the Person's vote on one answer back.</summary>
    private static Task<IResult> ClearAsync(
        HttpContext http,
        IConversations conversations,
        IAnswerFeedbackStore store,
        string remoteId,
        string messageId,
        CancellationToken cancellationToken)
        => ThreadEndpointRouteBuilderExtensions.ForOwnedAsync(http, conversations, remoteId, async (_, _) =>
        {
            await store.ClearAsync(UserOf(http).Id, remoteId, messageId, cancellationToken).ConfigureAwait(false);

            return TypedResults.NoContent();
        },
            cancellationToken);

    /// <summary>Whoever signed in. A route here has already proved they own the thread, so they are a Person.</summary>
    private static Caller UserOf(HttpContext http)
        => http.RequestServices.GetRequiredService<ICallerReader>().Read(http.User)
            ?? throw new InvalidOperationException("The Caller reader named nobody for a request that owns a thread.");

    /// <summary>Says what is wrong with a vote, or nothing when it can be kept.</summary>
    private static string? Check(string messageId, FeedbackBody body)
    {
        var limits = FeedbackSettings.Limits;

        if (messageId.Length > FeedbackSettings.MessageIdMaxLength)
        {
            return $"The message id may hold at most {FeedbackSettings.MessageIdMaxLength} characters.";
        }

        if (body.Rating is not (Up or Down))
        {
            return $"rating must be '{Up}' or '{Down}'.";
        }

        if (body.Reasons is { } reasons
            && (reasons.Count > limits.MaxReasons
                || reasons.Any(reason => string.IsNullOrWhiteSpace(reason) || reason.Length > limits.ReasonMaxLength)))
        {
            return $"reasons may hold at most {limits.MaxReasons} entries, each from 1 to {limits.ReasonMaxLength} characters.";
        }

        if (body.Note is { } note && note.Length > limits.NoteMaxLength)
        {
            return $"note may hold at most {limits.NoteMaxLength} characters.";
        }

        if (body.Question is null || body.Question.Length > limits.QuestionMaxLength)
        {
            return $"question must be given, and may hold at most {limits.QuestionMaxLength} characters.";
        }

        if (body.Answer is null || body.Answer.Length > limits.AnswerMaxLength)
        {
            return $"answer must be given, and may hold at most {limits.AnswerMaxLength} characters.";
        }

        if (body.Sources is { } sources
            && (sources.Count > limits.MaxSources
                || sources.Any(source => source is null
                    || source.Title is null
                    || source.Title.Length > limits.SourceTextMaxLength
                    || source.Locator?.Length > limits.SourceTextMaxLength)))
        {
            return $"sources may hold at most {limits.MaxSources} entries, each with a title and a locator of at most {limits.SourceTextMaxLength} characters.";
        }

        return null;
    }

    private static ProblemHttpResult Refuse(string detail)
        => TypedResults.Problem(detail, statusCode: StatusCodes.Status400BadRequest, title: "The request cannot be read.");
}
