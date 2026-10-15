namespace HubCore.Chatwoot.Models;

/// <summary>Who wrote a message.</summary>
public sealed class MessageSender
{
    /// <summary>The sender's id, among senders of its <see cref="Type"/>.</summary>
    public int Id { get; init; }

    /// <summary>
    /// The kind of sender: <c>contact</c>, <c>user</c> (a member of staff), or <c>agent_bot</c>. Newer
    /// Chatwoot versions may add more.
    /// </summary>
    public string? Type { get; init; }

    /// <summary>The sender's name.</summary>
    public string? Name { get; init; }

    /// <summary>A user's display name when one is set, else <see cref="Name"/>. Only users have it.</summary>
    public string? AvailableName { get; init; }
}
