namespace HubCore.Chatwoot.Models;

/// <summary>The body that sets a user's notification settings. Chatwoot replaces both lists with these.</summary>
public sealed class UpdateNotificationSettingsRequest
{
    /// <summary>Every kind of notification the user keeps by email.</summary>
    public required IReadOnlyList<string> SelectedEmailFlags { get; init; }

    /// <summary>Every kind of notification the user keeps as a push.</summary>
    public required IReadOnlyList<string> SelectedPushFlags { get; init; }
}
