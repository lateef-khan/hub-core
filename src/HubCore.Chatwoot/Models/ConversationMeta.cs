namespace HubCore.Chatwoot.Models;

/// <summary>Who a conversation is with and who holds it.</summary>
public sealed class ConversationMeta
{
    /// <summary>The contact the conversation is with.</summary>
    public Contact? Sender { get; init; }

    /// <summary>The team the conversation is assigned to, or <see langword="null"/> for none.</summary>
    public Team? Team { get; init; }

    /// <summary>The inbox's channel type, such as <c>Channel::Api</c>.</summary>
    public string? Channel { get; init; }
}
