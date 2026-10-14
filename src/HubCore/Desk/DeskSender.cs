namespace HubCore.Desk;

/// <summary>Who wrote a message in a Desk thread, read from its sender type.</summary>
internal enum DeskSender
{
    /// <summary>Nobody: an activity line, such as "Conversation was resolved".</summary>
    None,

    /// <summary>The Visitor, on any channel (Chatwoot's <c>contact</c>).</summary>
    Visitor,

    /// <summary>A person from the support team (Chatwoot's <c>user</c>).</summary>
    Staff,

    /// <summary>The Agent, on any channel (Chatwoot's <c>agent_bot</c>).</summary>
    Bot,
}
