using AgentCore.Application.Conversation.Commands;

namespace HubCore.Calls;

/// <summary>Used in place of OpenAI's SIP refer, which never says how the transfer went.</summary>
internal sealed partial class PhoneCallTransfer(IServiceScopeFactory scopes, ILogger<PhoneCallTransfer> logger) : IChannelCommandHandler<TransferCommand, CallTransferOutcome>
{
    /// <inheritdoc />
    public async Task<CallTransferOutcome> HandleAsync(TransferCommand command, ChannelCommandContext context, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(command);
        ArgumentNullException.ThrowIfNull(context);

        await using var scope = scopes.CreateAsyncScope();

        if (await TakenAsync(scope.ServiceProvider.GetRequiredService<IPhoneSystem>(), command.Target, context, cancellationToken).ConfigureAwait(false))
        {
            return CallTransferOutcome.Taken;
        }

        await scope.ServiceProvider.GetRequiredService<CallLines>().TransferFailedAsync(context.ConversationId, cancellationToken).ConfigureAwait(false);

        return CallTransferOutcome.NotTaken;
    }

    // A phone system that threw never took the call, and the caller is told a note was left either way.
    private async Task<bool> TakenAsync(IPhoneSystem phone, Uri target, ChannelCommandContext call, CancellationToken cancellationToken)
    {
        try
        {
            return await phone.TransferAsync(target, new PhoneTransfer(call.ConversationId, call.Headers), cancellationToken).ConfigureAwait(false);
        }
        catch (Exception e) when (e is not OperationCanceledException || !cancellationToken.IsCancellationRequested)
        {
            LogTransferFailed(e, call.ConversationId, target);
            return false;
        }
    }

    [LoggerMessage(Level = LogLevel.Error, Message = "The phone system failed to put call {ConversationId} through to {Target}.")]
    private partial void LogTransferFailed(Exception failure, string conversationId, Uri target);
}
