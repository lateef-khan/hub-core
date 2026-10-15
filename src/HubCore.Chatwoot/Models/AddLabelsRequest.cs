namespace HubCore.Chatwoot.Models;

/// <summary>The body that sets a conversation's labels. Chatwoot replaces the whole list with this one.</summary>
public sealed class AddLabelsRequest
{
    /// <summary>Every label the conversation keeps.</summary>
    public required IReadOnlyList<string> Labels { get; init; }
}
