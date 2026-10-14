using System.Globalization;

using AgentCore.Application.Ports;

using HubCore.Chatwoot.Models;
using HubCore.PublicChat;
using HubCore.Threads;

using Microsoft.AspNetCore.Mvc;
using Microsoft.Extensions.Options;

namespace HubCore.Desk;

/// <summary>
/// The door in front of the public turn route. It lets a turn run only on the Visitor's own
/// Desk conversation while the Agent has it, makes the Agent's copy, files the Desk ids on it for
/// the tools, and catches it up first, and posts the Agent's answer into the Desk once the Visitor has it.
/// </summary>
internal sealed class ChatwootTurnMiddleware(RequestDelegate next, string pattern)
{
    public async Task InvokeAsync(
        HttpContext context,
        IOptions<PublicChatOptions> publicChat,
        VisitorMessages visitorMessages,
        DeskConversations deskConversations,
        IConversations conversations,
        ChatwootCatchUp catchUp)
    {
        if (!HttpMethods.IsPost(context.Request.Method)
            || !context.Request.Path.StartsWithSegments(pattern, StringComparison.OrdinalIgnoreCase))
        {
            await next(context).ConfigureAwait(false);
            return;
        }

        var visitorHeader = publicChat.Value.VisitorHeader;
        var key = VisitorPrincipal.KeyOf(context.Request, publicChat.Value);
        var namedChat = await TurnConversation.ReadAgUiAsync(context.Request).ConfigureAwait(false);

        if (key is null
            || IdOf(context, ChatwootTurn.ConversationHeader) is not { } displayId
            || IdOf(context, ChatwootTurn.MessageHeader) is not { } messageId
            || namedChat.Length == 0)
        {
            await RefuseAsync(
                context,
                StatusCodes.Status400BadRequest,
                "Not a Desk turn.",
                $"Send {visitorHeader}, {ChatwootTurn.ConversationHeader}, {ChatwootTurn.MessageHeader}, and the conversation in the body.")
                .ConfigureAwait(false);
            return;
        }

        var cancellationToken = context.RequestAborted;
        IReadOnlyList<DeskMessage>? newestPage;
        Conversation conversation;

        try
        {
            newestPage = await visitorMessages.ListAsync(key, displayId, before: null, cancellationToken).ConfigureAwait(false);

            if (newestPage is null)
            {
                await RefuseAsync(context, StatusCodes.Status403Forbidden, "Not your chat.", "This Visitor has no such Desk conversation.")
                    .ConfigureAwait(false);
                return;
            }

            conversation = await deskConversations.GetAsync(displayId, cancellationToken).ConfigureAwait(false);
        }
        catch (HttpRequestException)
        {
            await RefuseAsync(context, StatusCodes.Status503ServiceUnavailable, "The Desk is not answering.", "Try again soon.")
                .ConfigureAwait(false);
            return;
        }

        if (!string.Equals(namedChat, ChatwootTurn.AgentCoreIdOf(conversation.Uuid), StringComparison.Ordinal))
        {
            await RefuseAsync(context, StatusCodes.Status403Forbidden, "Not your chat.", "The conversation does not match the Desk conversation.")
                .ConfigureAwait(false);
            return;
        }

        if (!DeskConversations.AgentHolds(conversation))
        {
            await RefuseAsync(context, StatusCodes.Status409Conflict, "A person has this chat.", "Post the message to the Desk only.")
                .ConfigureAwait(false);
            return;
        }

        var copy = await conversations.GetAsync(namedChat, cancellationToken).ConfigureAwait(false)
            ?? await conversations.CreateAsync(namedChat, cancellationToken).ConfigureAwait(false);

        var answerFrom = await catchUp
            .CatchUpAsync(copy, new ChatwootIds(displayId, key), messageId, newestPage, cancellationToken)
            .ConfigureAwait(false);

        context.Response.OnCompleted(() => ChatwootAnswer.PostInNewScopeAsync(context, namedChat, displayId, answerFrom));

        await next(context).ConfigureAwait(false);
    }

    private static int? IdOf(HttpContext context, string header)
        => int.TryParse(context.Request.Headers[header].ToString(), NumberStyles.None, CultureInfo.InvariantCulture, out var id) && id > 0
            ? id
            : null;

    private static async Task RefuseAsync(HttpContext context, int statusCode, string title, string detail)
    {
        context.Response.StatusCode = statusCode;

        await context.Response.WriteAsJsonAsync(new ProblemDetails
        {
            Status = statusCode,
            Title = title,
            Detail = detail,
        }).ConfigureAwait(false);
    }
}
