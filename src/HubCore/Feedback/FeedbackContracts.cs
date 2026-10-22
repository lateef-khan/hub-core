namespace HubCore.Feedback;

/// <summary>What the chat may send with a vote, so it can keep inside it before it sends.</summary>
/// <param name="NoteMaxLength">The most characters a note may hold.</param>
/// <param name="ReasonMaxLength">The most characters one reason may hold.</param>
/// <param name="MaxReasons">The most reasons a vote may carry.</param>
/// <param name="QuestionMaxLength">The most characters of the question a vote may carry.</param>
/// <param name="AnswerMaxLength">The most characters of the answer a vote may carry.</param>
/// <param name="MaxSources">The most cited sources a vote may carry.</param>
/// <param name="SourceTextMaxLength">The most characters the title, and the locator, of one cited source may hold.</param>
internal sealed record FeedbackSettings(
    int NoteMaxLength,
    int ReasonMaxLength,
    int MaxReasons,
    int QuestionMaxLength,
    int AnswerMaxLength,
    int MaxSources,
    int SourceTextMaxLength)
{
    /// <summary>The limits every vote is checked against.</summary>
    public static FeedbackSettings Limits { get; } = new(
        NoteMaxLength: 1_000,
        ReasonMaxLength: 60,
        MaxReasons: 8,
        QuestionMaxLength: 8_000,
        AnswerMaxLength: 32_000,
        MaxSources: 50,
        SourceTextMaxLength: 400);

    /// <summary>The longest message id a vote may name.</summary>
    public const int MessageIdMaxLength = 200;
}

/// <summary>One cited source, as the chat sends and reads it.</summary>
/// <param name="Title">The source's title.</param>
/// <param name="Locator">Where in the source the answer came from, or <see langword="null"/>.</param>
internal sealed record FeedbackSource(string Title, string? Locator);

/// <summary>A vote, as the chat sends it. The Person, the thread and the message come from the request, not the body.</summary>
/// <param name="Rating"><c>up</c> or <c>down</c>.</param>
/// <param name="Reasons">What the Person picked as wrong, or <see langword="null"/> for none.</param>
/// <param name="Note">What the Person wrote, or <see langword="null"/> for nothing.</param>
/// <param name="Question">The words the Person asked.</param>
/// <param name="Answer">The answer's text.</param>
/// <param name="Sources">The knowledge sources the answer cited, or <see langword="null"/> for none.</param>
internal sealed record FeedbackBody(
    string Rating,
    IReadOnlyList<string>? Reasons,
    string? Note,
    string Question,
    string Answer,
    IReadOnlyList<FeedbackSource>? Sources);

/// <summary>One vote the Person gave, as the chat reads it back.</summary>
/// <param name="MessageId">The id of the answer's message.</param>
/// <param name="Rating"><c>up</c> or <c>down</c>.</param>
/// <param name="Reasons">What the Person picked as wrong.</param>
/// <param name="Note">What the Person wrote, or <see langword="null"/>.</param>
internal sealed record FeedbackVote(string MessageId, string Rating, IReadOnlyList<string> Reasons, string? Note);

/// <summary>The votes a Person gave in one thread.</summary>
/// <param name="Votes">The votes, empty when they gave none.</param>
internal sealed record FeedbackVotes(IReadOnlyList<FeedbackVote> Votes);
