using AgentCore.Application.Hooks;
using AgentCore.Application.Hooks.Gates;
using AgentCore.Application.Ports;

using HubCore.PublicChat;

namespace HubCore.Threads;

/// <summary>
/// Lets a signed-in Person reach a conversation on the AG-UI routes only when they own it: the turns of every AG-UI route,
/// and the thread routes AgentCore maps beside them (older turns, a file, a file's link). A conversation somebody else
/// owns gets the same answer as one that does not exist.
/// </summary>
/// <remarks>
/// The public widget's AG-UI route is left alone: <c>ChatwootTurnFilter</c> checks the Visitor's chat on it. The
/// Responses route keeps <c>ThreadSessionFilter</c>, since AgentCore asks no hook about its conversation.
/// </remarks>
internal sealed class ThreadOwnerHook(IServiceScopeFactory scopes, IServiceProvider services) : AgentHook
{
    /// <inheritdoc />
    public override async ValueTask BeforeConversationAsync(ConversationGate gate, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(gate);

        if (!Guards(gate.Route, gate.Transport, PublicChatRoute.Of(services)))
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
    /// <param name="transport">How the request reached the route.</param>
    /// <param name="publicRoute">The public chat's route, or <see langword="null"/> when the host has none.</param>
    /// <returns>
    /// <see langword="true"/> for every AG-UI route but the public chat's, whatever pattern it is mapped on, and for
    /// AgentCore's AG-UI thread routes.
    /// </returns>
    internal static bool Guards(string route, EntryTransport transport, string? publicRoute)
        => (transport == EntryTransport.AgUi && !string.Equals(route, publicRoute, StringComparison.OrdinalIgnoreCase))
            || route.StartsWith(HubRoutes.ThreadRoutePrefix, StringComparison.OrdinalIgnoreCase);
}
