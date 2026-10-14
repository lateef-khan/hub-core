namespace HubCore.Chatwoot.Models;

/// <summary>One page of conversations.</summary>
public sealed class ConversationList
{
    /// <summary>The counts.</summary>
    public ConversationListMeta? Meta { get; init; }

    /// <summary>The conversations on this page.</summary>
    public IReadOnlyList<Conversation> Payload { get; init; } = [];
}

/// <summary>The counts on a page of conversations, on every page.</summary>
public sealed class ConversationListMeta
{
    /// <summary>How many match and are assigned to the caller.</summary>
    public int MineCount { get; init; }

    /// <summary>How many match and are assigned to nobody.</summary>
    public int UnassignedCount { get; init; }

    /// <summary>How many match.</summary>
    public int AllCount { get; init; }
}
