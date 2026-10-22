namespace HubCore.TestKit.Fakes;

/// <summary>An answer feedback store in memory, with its one rule: a Person has one vote per answer.</summary>
public sealed class InMemoryAnswerFeedbackStore : IAnswerFeedbackStore
{
    private readonly Dictionary<(string UserId, string ThreadId, string MessageId), AnswerFeedback> _votes = [];
    private readonly Lock _gate = new();

    /// <summary>Every vote kept now, in no set order.</summary>
    public IReadOnlyList<AnswerFeedback> All
    {
        get
        {
            lock (_gate)
            {
                return [.. _votes.Values];
            }
        }
    }

    /// <inheritdoc />
    public Task SaveAsync(AnswerFeedback feedback, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(feedback);

        lock (_gate)
        {
            _votes[(feedback.User.Id, feedback.ThreadId, feedback.MessageId)] = feedback;
        }

        return Task.CompletedTask;
    }

    /// <inheritdoc />
    public Task ClearAsync(string userId, string threadId, string messageId, CancellationToken cancellationToken)
    {
        lock (_gate)
        {
            _votes.Remove((userId, threadId, messageId));
        }

        return Task.CompletedTask;
    }

    /// <inheritdoc />
    public Task<IReadOnlyList<AnswerVote>> ListAsync(string userId, string threadId, CancellationToken cancellationToken)
    {
        lock (_gate)
        {
            return Task.FromResult<IReadOnlyList<AnswerVote>>([.. _votes.Values
                .Where(v => v.User.Id == userId && v.ThreadId == threadId)
                .Select(v => new AnswerVote(v.MessageId, v.Rating, v.Reasons, v.Note))]);
        }
    }
}
