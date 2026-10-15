using AgentCore.Application.Conversation.Commands;
using AgentCore.Domain.Audit;

using HubCore.Calls;

using Xunit;

namespace HubCore.Tests.Calls;

public sealed class EndCallToolTests
{
    // The agent's own end: AgentCore hangs up once the caller heard the goodbye, so the model is told to give one.
    [Fact]
    public void ItAsksTheConversationToEndAsTheAgentsOwnEnd()
    {
        var conversation = new RecordingControl(ChannelCommandResult.Scheduled);

        var answer = EndCallTool.End(conversation);

        Assert.Equal(new EndCommand(ConversationEndReason.AgentCompleted), Assert.Single(conversation.Asked));
        Assert.Equal(EndCallTool.Ending, answer);
    }

    [Theory]
    [InlineData(ChannelCommandResult.Ending, EndCallTool.AlreadyEnding)]
    [InlineData(ChannelCommandResult.NotSupported, EndCallTool.NoCall)]
    public void ItTellsTheModelWhenThereIsNothingToEnd(ChannelCommandResult result, string answer)
    {
        Assert.Equal(answer, EndCallTool.End(new RecordingControl(result)));
    }

    private sealed class RecordingControl(ChannelCommandResult answer) : IChannelControl
    {
        public List<ChannelCommand> Asked { get; } = [];

        public ChannelCommandResult Send(ChannelCommand command)
        {
            Asked.Add(command);
            return answer;
        }
    }
}
