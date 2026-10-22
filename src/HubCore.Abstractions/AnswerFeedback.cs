namespace HubCore;

/// <summary>
/// One Person's vote on one answer, with what the Implementation needs to act on it. A Person has one vote per answer:
/// a new one replaces the one before.
/// </summary>
/// <param name="User">The Person who voted.</param>
/// <param name="ThreadId">The id of the thread the answer is in.</param>
/// <param name="MessageId">The id of the answer's message in that thread.</param>
/// <param name="Rating">Whether the Person found the answer good or bad.</param>
/// <param name="Reasons">
/// What the Person picked as wrong with a bad answer, such as <c>Wrong answer</c>, <c>Missing info</c> or
/// <c>Wrong part</c>. Empty for a good answer, or when they picked none.
/// </param>
/// <param name="Note">What the Person wrote about it, or <see langword="null"/> when they wrote nothing.</param>
/// <param name="Question">The words the Person asked, as the chat sent them.</param>
/// <param name="Answer">The answer's text, as the chat sent it.</param>
/// <param name="Sources">The knowledge sources the answer cited, empty when it cited none.</param>
public sealed record AnswerFeedback(
    Caller User,
    string ThreadId,
    string MessageId,
    AnswerRating Rating,
    IReadOnlyList<string> Reasons,
    string? Note,
    string Question,
    string Answer,
    IReadOnlyList<AnswerSource> Sources);
