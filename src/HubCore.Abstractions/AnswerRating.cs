namespace HubCore;

/// <summary>Whether a Person found an Agent's answer good or bad.</summary>
public enum AnswerRating
{
    /// <summary>The thumbs up: the answer was good.</summary>
    Up = 0,

    /// <summary>The thumbs down: the answer was wrong, thin, or off the point.</summary>
    Down = 1,
}
