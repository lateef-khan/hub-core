namespace HubCore.Desk;

/// <summary>
/// What the Hub chooses about the Desk: which inboxes its chats and its phone calls live in. Where the Desk is and the
/// keys it is talked to with are the Chatwoot client's settings.
/// </summary>
public sealed class DeskOptions
{
    /// <summary>The configuration section these are bound from.</summary>
    public const string SectionName = "Desk";

    /// <summary>The Chat inbox's public identifier, which its public (Visitor) API is addressed by.</summary>
    public string InboxIdentifier { get; set; } = string.Empty;

    /// <summary>
    /// The Chat inbox's number in the account, which the staff API is addressed by. Desk users are put in it.
    /// </summary>
    public int InboxId { get; set; }

    /// <summary>
    /// The Phone inbox's number in the account. Phone calls place a caller's contact and conversation in it, the ring
    /// note and the assignment of a conversation to the person who answers look only in it, and Desk users are put in
    /// it too.
    /// </summary>
    public int PhoneInboxId { get; set; }
}
