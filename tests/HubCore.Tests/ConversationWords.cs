using AgentCore.Application.Ports;
using AgentCore.Application.Transcript;

namespace HubCore.Tests;

/// <summary>
/// Reads a test conversation's words through the door, which hands out windows and never the
/// whole. A test conversation is a few turns, so a window of <see cref="Turns"/> is all of it.
/// </summary>
internal static class ConversationWords
{
    /// <summary>More turns than any test conversation holds.</summary>
    private const int Turns = 100;

    /// <summary>Every word of a conversation, oldest first.</summary>
    public static async Task<IReadOnlyList<ConversationMessage>> AllAsync(
        this IConversations conversations, string conversationId, CancellationToken cancellationToken)
    {
        var stored = await conversations.LoadWindowAsync(conversationId, new TranscriptWindow(null, Turns), cancellationToken);
        return stored?.Messages ?? [];
    }
}
