using AgentCore.Application.Ports;

using Microsoft.AspNetCore.Mvc;

namespace HubCore.Threads;

/// <summary>
/// Refuses a turn that names a thread the caller does not own. AgentCore opens an owned thread itself.
/// </summary>
internal sealed class ThreadSessionMiddleware(RequestDelegate next, string pattern)
{
    public async Task InvokeAsync(HttpContext context, IConversations conversations)
    {
        if (!context.Request.Path.StartsWithSegments(pattern, StringComparison.OrdinalIgnoreCase))
        {
            await next(context).ConfigureAwait(false);
            return;
        }

        var namedThread = await TurnConversation.ReadResponsesAsync(context.Request).ConfigureAwait(false);

        // A turn that names no thread is a new conversation, and AgentCore mints the conversation for it.
        // Nothing here has an opinion about that.
        if (namedThread.Length == 0 || ThreadOwnerKey.Of(context.RequestServices, context.User) is not { } key)
        {
            await next(context).ConfigureAwait(false);
            return;
        }

        if (await ThreadOwnership.ReadAsync(conversations, namedThread, key, context.RequestAborted).ConfigureAwait(false)
            is null)
        {
            await RefuseAsync(context, namedThread).ConfigureAwait(false);
            return;
        }

        await next(context).ConfigureAwait(false);
    }

    private static async Task RefuseAsync(HttpContext context, string namedThread)
    {
        context.Response.StatusCode = StatusCodes.Status404NotFound;

        await context.Response.WriteAsJsonAsync(new ProblemDetails
        {
            Status = StatusCodes.Status404NotFound,
            Title = "No such thread.",
            Detail = $"This caller has no thread named '{namedThread}'.",
        }).ConfigureAwait(false);
    }
}
