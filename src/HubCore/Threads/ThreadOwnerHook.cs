using AgentCore.Application.Hooks;
using AgentCore.Application.Hooks.Gates;
using AgentCore.Application.Ports;

namespace HubCore.Threads;

/// <summary>
/// Lets a signed-in Person reach a conversation on the AG-UI routes only when they own it: the chat's turns, and the
/// thread routes AgentCore maps beside them (older turns, a file, a file's link). A conversation somebody else owns
/// gets the same answer as one that does not exist.
/// </summary>
/// <remarks>
/// The public widget's AG-UI route is left alone: <c>ChatwootTurnMiddleware</c> checks the Visitor's chat before it.
/// The Responses route keeps <c>ThreadSessionMiddleware</c>.
/// </remarks>
internal sealed class ThreadOwnerHook(IServiceScopeFactory scopes) : AgentHook
{
    /// <inheritdoc />
    public override async ValueTask BeforeConversationAsync(ConversationGate gate, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(gate);

        if (!Guards(gate.Route))
        {
            return;
        }

        // AgentCore builds its hooks while it boots, so the Caller reader and the store are taken per call, in a scope
        // of their own: the Implementation's reader may be scoped.
        await using var scope = scopes.CreateAsyncScope();

        if (ThreadOwnerKey.Of(scope.ServiceProvider, gate.User) is not { } key
            || await ThreadOwnership
                .ReadAsync(scope.ServiceProvider.GetRequiredService<IConversations>(), gate.ConversationId, key, cancellationToken)
                .ConfigureAwait(false) is null)
        {
            gate.Refuse();
        }
    }

    /// <summary>Whether a route is one this hook guards.</summary>
    /// <param name="route">The route pattern that matched.</param>
    /// <returns><see langword="true"/> for the signed-in AG-UI route and AgentCore's AG-UI thread routes.</returns>
    internal static bool Guards(string route)
        => string.Equals(route, HubRoutes.ChatAgUiPattern, StringComparison.OrdinalIgnoreCase)
            || route.StartsWith(HubRoutes.ThreadRoutePrefix, StringComparison.OrdinalIgnoreCase);
}
