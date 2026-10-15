using AgentCore.Application.Conversation.Commands;
using AgentCore.Application.Hooks;
using AgentCore.Application.Hooks.Gates;
using AgentCore.Application.Hooks.Notices;
using AgentCore.Application.Ports;

namespace HubCore.Calls;

/// <summary>
/// Puts each phone call on the caller's Desk thread and writes the call into it.
/// </summary>
internal sealed class ChatwootPhoneHook(IServiceScopeFactory scopes, IServiceProvider services) : AgentHook
{
    // AgentCore builds its hooks while it boots, before IConversations exists, so PhoneLookups is taken on first use.
    private PhoneLookups Lookups => field ??= services.GetRequiredService<PhoneLookups>();

    /// <inheritdoc />
    public override ValueTask BeforeCallAsync(CallGate gate, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(gate);

        var conversationId = PhoneThreads.ConversationIdOf(gate.CallId);
        var from = gate.From;

        _ = Lookups.Start(conversationId, token => OpenAsync(conversationId, from, token));
        gate.Accept(conversationId);
        return default;
    }

    /// <inheritdoc />
    public override ValueTask BeforeRunAsync(RunGate gate, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(gate);

        // A run never waits for the lookup: a run that starts before it is done goes without the brief.
        if (gate.Scope.ConversationId is { } conversationId && Lookups.BriefOf(conversationId) is { } brief)
        {
            gate.AddInstructions(brief);
        }

        return default;
    }

    /// <inheritdoc />
    public override async ValueTask OnCallStartedAsync(CallStarted notice, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(notice);

        await TellVoiceAsync(notice.Scope, cancellationToken).ConfigureAwait(false);
        await WithLinesAsync(lines => lines.StartedAsync(notice, cancellationToken)).ConfigureAwait(false);
    }

    /// <inheritdoc />
    public override ValueTask OnLineSpokenAsync(LineSpoken notice, CancellationToken cancellationToken)
        => WithLinesAsync(lines => lines.LineAsync(notice, cancellationToken));

    /// <inheritdoc />
    public override ValueTask OnConversationEndedAsync(ConversationEnded notice, CancellationToken cancellationToken)
        => WithLinesAsync(lines => lines.EndedAsync(notice, cancellationToken));

    private async Task<string?> OpenAsync(string conversationId, string? from, CancellationToken cancellationToken)
    {
        await using var scope = scopes.CreateAsyncScope();
        return await scope.ServiceProvider.GetRequiredService<PhoneThreads>().OpenAsync(conversationId, from, cancellationToken).ConfigureAwait(false);
    }

    // The voice greets before the lookup is done, so it hears the brief whenever the lookup ends, as silent context.
    private async Task TellVoiceAsync(HookScope call, CancellationToken cancellationToken)
    {
        if (call is not { Entry: { } entry, ConversationId: { } conversationId }
            || await Lookups.BriefAsync(conversationId, cancellationToken).ConfigureAwait(false) is not { } brief)
        {
            return;
        }

        await using var scope = scopes.CreateAsyncScope();
        var sessions = scope.ServiceProvider.GetRequiredService<IConversationSessionRegistry>().Sessions;

        if (await sessions.TryGetAsync(entry, conversationId, cancellationToken).ConfigureAwait(false) is { } session)
        {
            _ = session.Send(new AddVoiceContextCommand(brief));
        }
    }

    private async ValueTask WithLinesAsync(Func<CallLines, Task> post)
    {
        await using var scope = scopes.CreateAsyncScope();
        await post(scope.ServiceProvider.GetRequiredService<CallLines>()).ConfigureAwait(false);
    }
}
