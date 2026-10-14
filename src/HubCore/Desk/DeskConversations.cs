using HubCore.Chatwoot;
using HubCore.Chatwoot.Models;

namespace HubCore.Desk;

/// <summary>Reads a Desk conversation and hands it to staff, as the bot.</summary>
internal sealed class DeskConversations([FromKeyedServices(DeskIdentities.Bot)] ChatwootClient bot)
{
    /// <summary>Reads a conversation.</summary>
    /// <param name="conversationId">The Desk conversation's display id.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    public Task<Conversation> GetAsync(int conversationId, CancellationToken cancellationToken)
        => bot.Conversations.GetAsync(conversationId, cancellationToken);

    /// <summary>Whether the Agent is in charge: the bot holds the conversation, so it is pending.</summary>
    public static bool AgentHolds(Conversation conversation)
    {
        ArgumentNullException.ThrowIfNull(conversation);

        return conversation.Status == ConversationStatus.Pending;
    }

    /// <summary>
    /// Opens a pending conversation for staff. It must be the bot that opens it, so Chatwoot runs its bot handoff and
    /// alerts staff.
    /// </summary>
    /// <param name="conversationId">The Desk conversation's display id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public Task HandToStaffAsync(int conversationId, CancellationToken cancellationToken)
        => bot.Conversations.ToggleStatusAsync(conversationId, new ToggleStatusRequest { Status = ConversationStatus.Open }, cancellationToken);
}
