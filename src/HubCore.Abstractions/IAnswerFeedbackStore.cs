namespace HubCore;

/// <summary>
/// Where the Implementation keeps the votes Persons give the Agent's answers. It is optional: with none registered the
/// chat shows no thumbs and Hub Core maps no feedback route. Hub Core owns no database, so the Implementation keeps the
/// votes where it likes and decides who reads them.
/// </summary>
public interface IAnswerFeedbackStore
{
    /// <summary>Keeps a vote, in place of the Person's earlier vote on the same answer.</summary>
    /// <param name="feedback">The vote. A Person is one <see cref="Caller.Id"/>; an answer is a thread id and a message id.</param>
    /// <param name="cancellationToken">Cancels the write.</param>
    /// <returns>A task that ends when the vote is kept.</returns>
    Task SaveAsync(AnswerFeedback feedback, CancellationToken cancellationToken);

    /// <summary>Takes back a Person's vote on an answer. A Person with no vote there is left as they are.</summary>
    /// <param name="userId">The Person's <see cref="Caller.Id"/>.</param>
    /// <param name="threadId">The id of the thread the answer is in.</param>
    /// <param name="messageId">The id of the answer's message.</param>
    /// <param name="cancellationToken">Cancels the write.</param>
    /// <returns>A task that ends when the vote is gone.</returns>
    Task ClearAsync(string userId, string threadId, string messageId, CancellationToken cancellationToken);

    /// <summary>Lists a Person's own votes in one thread, so the chat can show them again.</summary>
    /// <param name="userId">The Person's <see cref="Caller.Id"/>.</param>
    /// <param name="threadId">The id of the thread.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The Person's votes in that thread, empty when they gave none.</returns>
    Task<IReadOnlyList<AnswerVote>> ListAsync(string userId, string threadId, CancellationToken cancellationToken);
}
