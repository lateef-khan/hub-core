namespace HubCore;

/// <summary>What a Person voted on one answer, as the chat shows it back to them.</summary>
/// <param name="MessageId">The id of the answer's message.</param>
/// <param name="Rating">Whether the Person found the answer good or bad.</param>
/// <param name="Reasons">What the Person picked as wrong with the answer.</param>
/// <param name="Note">What the Person wrote about it, or <see langword="null"/> when they wrote nothing.</param>
public sealed record AnswerVote(string MessageId, AnswerRating Rating, IReadOnlyList<string> Reasons, string? Note);
