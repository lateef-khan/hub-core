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

    /// <summary>The contact a conversation is with.</summary>
    /// <param name="conversation">The conversation, as the bot read it.</param>
    /// <returns>The contact's id.</returns>
    public static int ContactOf(Conversation conversation)
    {
        ArgumentNullException.ThrowIfNull(conversation);

        return conversation.Meta?.Sender?.Id ?? throw new InvalidOperationException($"Conversation {conversation.Id} names no contact.");
    }

    /// <summary>Whether the Agent is in charge: the bot holds the conversation, so it is pending.</summary>
    public static bool AgentHolds(Conversation conversation)
    {
        ArgumentNullException.ThrowIfNull(conversation);

        return conversation.Status == ConversationStatus.Pending;
    }

    /// <summary>Whether staff hold the conversation: the handoff opened it and nobody has resolved it.</summary>
    /// <param name="conversation">The conversation, as Chatwoot shows it.</param>
    public static bool StaffHold(Conversation conversation)
    {
        ArgumentNullException.ThrowIfNull(conversation);

        return conversation.Status == ConversationStatus.Open;
    }

    /// <summary>
    /// Opens a pending conversation for staff. It must be the bot that opens it, so Chatwoot runs its bot handoff and
    /// alerts staff.
    /// </summary>
    /// <param name="conversationId">The Desk conversation's display id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public Task HandToStaffAsync(int conversationId, CancellationToken cancellationToken)
        => bot.Conversations.ToggleStatusAsync(conversationId, new ToggleStatusRequest { Status = ConversationStatus.Open }, cancellationToken);

    /// <summary>Gives a conversation to a team, as the bot.</summary>
    /// <param name="conversationId">The Desk conversation's display id.</param>
    /// <param name="teamId">The team, from the teams list.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public Task AssignTeamAsync(int conversationId, int teamId, CancellationToken cancellationToken)
        => bot.ConversationAssignments.AssignAsync(conversationId, new AssignConversationRequest { TeamId = teamId }, cancellationToken);

    /// <summary>Gives a conversation to one member of staff, as the bot.</summary>
    /// <param name="conversationId">The Desk conversation's display id.</param>
    /// <param name="staffId">The member of staff's Desk user id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    public Task AssignStaffAsync(int conversationId, int staffId, CancellationToken cancellationToken)
        => bot.ConversationAssignments.AssignAsync(conversationId, new AssignConversationRequest { AssigneeId = staffId }, cancellationToken);
}
