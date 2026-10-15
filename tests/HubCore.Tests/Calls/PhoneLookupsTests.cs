using AgentCore.Application.Conversation;
using AgentCore.Application.Conversation.Memory;

using HubCore.Calls;

using Xunit;

namespace HubCore.Tests.Calls;

public sealed class PhoneLookupsTests
{
    private const string Call = "call_live_1";

    // A call is answered before its thread is found, and a run never waits for the lookup.
    [Fact]
    public async Task ARunGetsTheBriefOnlyOnceTheLookupIsDone()
    {
        var lookups = new PhoneLookups(new Conversations(new InMemoryConversationStore(), blobs: null), TimeProvider.System);
        var found = new TaskCompletionSource<string?>(TaskCreationOptions.RunContinuationsAsynchronously);

        var lookup = lookups.Start(Call, _ => found.Task);
        var whileLooking = lookups.BriefOf(Call);
        found.SetResult("A staff note from this caller's earlier chat.");
        await lookup;

        Assert.Null(whileLooking);
        Assert.Equal("A staff note from this caller's earlier chat.", lookups.BriefOf(Call));
    }
}
