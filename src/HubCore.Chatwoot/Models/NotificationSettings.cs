namespace HubCore.Chatwoot.Models;

/// <summary>
/// What a user is told about in the account: one flag per kind of notification, for email and for push. A flag is its
/// kind's name behind <c>email_</c> or <c>push_</c>, such as <c>push_conversation_creation</c>.
/// </summary>
public sealed class NotificationSettings
{
    /// <summary>The kinds of notification the user gets by email.</summary>
    public IReadOnlyList<string> SelectedEmailFlags { get; init; } = [];

    /// <summary>The kinds of notification the user gets as a push in the browser.</summary>
    public IReadOnlyList<string> SelectedPushFlags { get; init; } = [];
}
