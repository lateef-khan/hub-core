namespace HubCore.Chatwoot;

/// <summary>
/// The client cannot finish a call for a reason that is not an HTTP refusal, such as a conversation
/// that never stops paging.
/// </summary>
public sealed class ChatwootException : Exception
{
    /// <summary>Creates the exception.</summary>
    /// <param name="message">What went wrong.</param>
    public ChatwootException(string message)
        : base(message)
    {
    }
}
