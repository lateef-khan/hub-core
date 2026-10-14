namespace HubCore.Desk;

/// <summary>
/// What the Hub chooses about the Desk: which inbox its chats live in. Where the Desk is and the keys it is talked to
/// with are the Chatwoot client's settings.
/// </summary>
public sealed class DeskOptions
{
    /// <summary>The configuration section these are bound from.</summary>
    public const string SectionName = "Desk";

    /// <summary>The inbox's public identifier, which its public (Visitor) API is addressed by.</summary>
    public string InboxIdentifier { get; set; } = string.Empty;
}
