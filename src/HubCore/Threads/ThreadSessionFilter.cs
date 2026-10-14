using AgentCore.Application.Ports;

using Microsoft.AspNetCore.Mvc;

namespace HubCore.Threads;

/// <summary>
/// Refuses a Responses turn that names a thread the caller does not own. AgentCore opens an owned thread itself. It sits
/// on the endpoint, so it runs after the host's sign-in whatever order the pipeline has.
/// </summary>
internal sealed class ThreadSessionFilter : IEndpointFilter
{
    public async ValueTask<object?> InvokeAsync(EndpointFilterInvocationContext context, EndpointFilterDelegate next)
    {
        ArgumentNullException.ThrowIfNull(context);
        ArgumentNullException.ThrowIfNull(next);

        var http = context.HttpContext;
        var namedThread = await TurnConversation.ReadResponsesAsync(http.Request).ConfigureAwait(false);

        // A turn that names no thread is a new conversation, and AgentCore mints the conversation for it.
        if (namedThread.Length == 0 || ThreadOwnerKey.Of(http.RequestServices, http.User) is not { } key)
        {
            return await next(context).ConfigureAwait(false);
        }

        var conversations = http.RequestServices.GetRequiredService<IConversations>();

        if (await ThreadOwnership.ReadAsync(conversations, namedThread, key, http.RequestAborted).ConfigureAwait(false) is null)
        {
            return TypedResults.NotFound(new ProblemDetails
            {
                Status = StatusCodes.Status404NotFound,
                Title = "No such thread.",
                Detail = $"This caller has no thread named '{namedThread}'.",
            });
        }

        return await next(context).ConfigureAwait(false);
    }
}
