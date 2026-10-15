using System.Security.Claims;

using AgentCore.Application.Hooks;
using AgentCore.Application.Hooks.Gates;

namespace HubCore.Agents;

/// <summary>
/// The signed-in chat route names no entry, because which Agent a Caller talks to depends on who they are. Every other
/// AgentCore route names its entry in the URL, such as the public chat or a phone call, so this hook leaves those alone
/// and never asks the entry Agent picker. It runs before a phone webhook's signature check, so it must stay cheap.
/// <c>AddThreads</c> adds it with the signed-in chat.
/// </summary>
internal sealed class EntryAgentHook(IServiceScopeFactory scopes) : AgentHook
{
    /// <inheritdoc />
    public override async ValueTask BeforeEntryAsync(EntryGate gate, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(gate);

        if (gate.RequestedEntry is not null)
        {
            return;
        }

        // AgentCore builds its hooks while it boots, so the picker is taken per call, in a scope of its own: the
        // Implementation's picker may be scoped.
        await using var scope = scopes.CreateAsyncScope();
        var picker = scope.ServiceProvider.GetRequiredService<IEntryAgentPicker>();

        // A Caller who gets no Agent gets no choice, and AgentCore refuses a route left with no entry.
        if (await picker.PickAsync(gate.User ?? new ClaimsPrincipal(), cancellationToken).ConfigureAwait(false) is { } entry)
        {
            gate.Choose(entry);
        }
    }
}
