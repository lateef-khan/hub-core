using HubCore.Chatwoot.Models;

namespace HubCore.Chatwoot;

/// <summary>Who holds a conversation, through the Application API.</summary>
public sealed class ConversationAssignmentsClient
{
    private readonly ChatwootConnection connection;

    internal ConversationAssignmentsClient(ChatwootConnection connection) => this.connection = connection;

    /// <summary>Assigns a conversation to an agent or a team.</summary>
    /// <param name="conversationId">The conversation's display id.</param>
    /// <param name="request">The agent or the team.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <exception cref="ChatwootApiException">Chatwoot refused the call.</exception>
    public Task AssignAsync(int conversationId, AssignConversationRequest request, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(request);

        return connection.SendAsync(
            HttpMethod.Post,
            connection.Account($"{ConversationsClient.Route(conversationId)}/assignments"),
            request,
            ChatwootCredential.Application,
            cancellationToken);
    }
}
