namespace HubCore.Chatwoot.Models;

/// <summary>What a contact create answers.</summary>
public sealed class CreateContactResponse
{
    /// <summary>The new contact.</summary>
    public Contact? Contact { get; init; }

    /// <summary>
    /// The contact's place in the inbox the create named, or <see langword="null"/> when it named none.
    /// </summary>
    public ContactInbox? ContactInbox { get; init; }
}
