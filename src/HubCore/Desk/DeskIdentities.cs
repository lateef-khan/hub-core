namespace HubCore.Desk;

/// <summary>
/// The keys of the Chatwoot clients the Desk acts as. Each key has its own section under <c>Chatwoot</c>
/// (<c>Chatwoot:Bot</c>) that holds that identity's token; <c>Chatwoot:BaseUrl</c> and <c>Chatwoot:AccountId</c> are
/// shared. Take a client with <c>[FromKeyedServices(DeskIdentities.Bot)]</c>.
/// </summary>
public static class DeskIdentities
{
    /// <summary>
    /// The Agent's agent bot. Its messages show as the Agent, and only the bot opening a pending conversation runs
    /// Chatwoot's bot handoff, which alerts staff.
    /// </summary>
    public const string Bot = "bot";

    /// <summary>
    /// A plain Desk agent that is a member of the inbox. It reads and searches what the bot token cannot: teams,
    /// contacts, and the conversations of a contact.
    /// </summary>
    public const string Service = "service";

    /// <summary>
    /// A Desk administrator. It reads who is in the account and adds members to the inbox, which only an
    /// administrator may do. The Launcher uses it to make Desk users.
    /// </summary>
    public const string Admin = "admin";

    /// <summary>
    /// The Platform App. It makes Desk users, puts them in the account, and asks for their one-time sign-in links.
    /// Its section holds only <c>PlatformToken</c>; it makes no Application API call.
    /// </summary>
    public const string Platform = "platform";
}
