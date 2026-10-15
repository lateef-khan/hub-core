using AgentCore.Application.Conversation.Commands;
using AgentCore.Domain.Audit;

namespace HubCore.Calls;

/// <summary>
/// Ends a phone call when the caller is done. It asks AgentCore to end the conversation; the phone vendor hangs up once
/// the caller heard the answer, so the agent's goodbye is still spoken.
/// </summary>
internal static class EndCallTool
{
    /// <summary>The answer when the call will end after the goodbye.</summary>
    public const string Ending = "The call ends once the caller hears your answer. Answer with one short goodbye.";

    /// <summary>The answer when the conversation was already ending.</summary>
    public const string AlreadyEnding = "The call is already ending. Answer with one short goodbye.";

    /// <summary>The answer when this conversation carries no call that can end, such as a web chat.</summary>
    public const string NoCall = "There is no phone call to end here. Carry on with the conversation.";

    /// <summary>Asks the conversation to end.</summary>
    /// <param name="channel">The door to the call, from the tool's scope.</param>
    /// <returns>One sentence for the model.</returns>
    public static string End(IChannelControl channel)
    {
        ArgumentNullException.ThrowIfNull(channel);

        return channel.Send(new EndCommand(ConversationEndReason.AgentCompleted)) switch
        {
            ChannelCommandResult.Scheduled => Ending,
            ChannelCommandResult.Ending => AlreadyEnding,
            ChannelCommandResult.NotSupported => NoCall,
            _ => NoCall,
        };
    }
}
