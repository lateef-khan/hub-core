using System.Globalization;

using AgentCore.Application.Ports;

using HubCore.Chatwoot.Models;
using HubCore.PublicChat;
using HubCore.Threads;

using Microsoft.AspNetCore.Http.HttpResults;
using Microsoft.AspNetCore.Mvc;
using Microsoft.Extensions.Options;

namespace HubCore.Desk;

/// <summary>
/// The door on the public turn route. It lets a turn run only on the Visitor's own Desk conversation while the Agent
/// has it, makes the Agent's copy, files the Desk ids on it for the tools, and catches it up first, and posts the
/// Agent's answer into the Desk once the Visitor has it. <c>MapHubCore</c> puts it on the public chat's endpoint when the
/// Desk is added, so it guards whatever route <see cref="PublicChatOptions.Pattern"/> and
/// <see cref="PublicChatOptions.Entry"/> make.
/// </summary>
internal sealed class ChatwootTurnFilter : IEndpointFilter
{
    public async ValueTask<object?> InvokeAsync(EndpointFilterInvocationContext invocation, EndpointFilterDelegate next)
    {
        ArgumentNullException.ThrowIfNull(invocation);
        ArgumentNullException.ThrowIfNull(next);

        var context = invocation.HttpContext;
        var services = context.RequestServices;
        var publicChat = services.GetRequiredService<IOptions<PublicChatOptions>>();
        var visitorMessages = services.GetRequiredService<VisitorMessages>();
        var deskConversations = services.GetRequiredService<DeskConversations>();
        var conversations = services.GetRequiredService<IConversations>();
        var catchUp = services.GetRequiredService<ChatwootCatchUp>();

        var visitorHeader = publicChat.Value.VisitorHeader;
        var key = VisitorPrincipal.KeyOf(context.Request, publicChat.Value);
        var namedChat = await TurnConversation.ReadAgUiAsync(context.Request).ConfigureAwait(false);

        if (key is null
            || IdOf(context, ChatwootTurn.ConversationHeader) is not { } displayId
            || IdOf(context, ChatwootTurn.MessageHeader) is not { } messageId
            || namedChat.Length == 0)
        {
            return Refuse(
                StatusCodes.Status400BadRequest,
                "Not a Desk turn.",
                $"Send {visitorHeader}, {ChatwootTurn.ConversationHeader}, {ChatwootTurn.MessageHeader}, and the conversation in the body.");
        }

        var cancellationToken = context.RequestAborted;
        IReadOnlyList<DeskMessage>? newestPage;
        Conversation conversation;

        try
        {
            newestPage = await visitorMessages.ListAsync(key, displayId, before: null, cancellationToken).ConfigureAwait(false);

            if (newestPage is null)
            {
                return Refuse(StatusCodes.Status403Forbidden, "Not your chat.", "This Visitor has no such Desk conversation.");
            }

            conversation = await deskConversations.GetAsync(displayId, cancellationToken).ConfigureAwait(false);
        }
        catch (HttpRequestException)
        {
            return Refuse(StatusCodes.Status503ServiceUnavailable, "The Desk is not answering.", "Try again soon.");
        }

        if (!string.Equals(namedChat, ChatwootTurn.AgentCoreIdOf(conversation.Uuid), StringComparison.Ordinal))
        {
            return Refuse(StatusCodes.Status403Forbidden, "Not your chat.", "The conversation does not match the Desk conversation.");
        }

        if (!DeskConversations.AgentHolds(conversation))
        {
            return Refuse(StatusCodes.Status409Conflict, "A person has this chat.", "Post the message to the Desk only.");
        }

        var copy = await conversations.GetAsync(namedChat, cancellationToken).ConfigureAwait(false)
            ?? await conversations.CreateAsync(namedChat, cancellationToken).ConfigureAwait(false);

        var answerFrom = await catchUp
            .CatchUpAsync(copy, new ChatwootIds(displayId, key), messageId, newestPage, cancellationToken)
            .ConfigureAwait(false);

        context.Response.OnCompleted(() => ChatwootAnswer.PostInNewScopeAsync(context, namedChat, displayId, answerFrom));

        return await next(invocation).ConfigureAwait(false);
    }

    private static int? IdOf(HttpContext context, string header)
        => int.TryParse(context.Request.Headers[header].ToString(), NumberStyles.None, CultureInfo.InvariantCulture, out var id) && id > 0
            ? id
            : null;

    private static JsonHttpResult<ProblemDetails> Refuse(int statusCode, string title, string detail)
        => TypedResults.Json(
            new ProblemDetails
            {
                Status = statusCode,
                Title = title,
                Detail = detail,
            },
            statusCode: statusCode);
}
