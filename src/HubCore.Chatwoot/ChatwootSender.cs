namespace HubCore.Chatwoot;

/// <summary>Who wrote a message in a Chatwoot thread, read from its <c>sender.type</c>.</summary>
public enum ChatwootSender
{
    /// <summary>Nobody: an activity line, such as "Conversation was resolved".</summary>
    None,

    /// <summary>The customer (Chatwoot's <c>contact</c>).</summary>
    Customer,

    /// <summary>A person from the support team (Chatwoot's <c>user</c>).</summary>
    Staff,

    /// <summary>The AI, on any channel (Chatwoot's <c>agent_bot</c>).</summary>
    Bot,
}
