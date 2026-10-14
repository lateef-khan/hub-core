using AgentCore.Application.Conversation;
using AgentCore.Application.Conversation.Memory;
using AgentCore.Application.Ports;
using AgentCore.Application.Transcript;

using HubCore.Desk;
using HubCore.TestKit;

using Microsoft.Extensions.Options;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Desk;

/// <summary>
/// How the AI's copy catches up with Chatwoot before a turn. The pages are a live
/// Chatwoot's: "Visitor 1" to "Bot 40" while the AI had the chat, then "Staff 41", "Visitor 42",
/// and "Staff 43" while a person had it, then "Visitor 44", and "Visitor 45" (id 147), which is
/// the message of the turn.
/// </summary>
public sealed class ChatwootCatchUpTests
{
    private const int TurnMessageId = 147;

    /// <summary>What the AI reads for "Staff 41", "Visitor 42", and "Staff 43".</summary>
    private const string StaffPhase =
        """
        While you were away, a person from our support team had this chat with the customer. You did not write these lines.
        Matthew (support team): Staff 41
        Customer: Visitor 42
        Matthew (support team): Staff 43
        What the support team said or promised, the company said and promised. Do not deny it or change it.
        """;

    /// <summary>
    /// What the AI reads for a phone call. <c>catchup_phone</c> is local Chatwoot's page: 141 a phone line, 142 typed
    /// in the web chat, 143 to 145 a phone call (the caller, the phone assistant, the caller), and 146 typed in the web
    /// chat, which is the message of the turn.
    /// </summary>
    private const string PhoneCall =
        """
        While you were away, the customer phoned in and spoke with our phone assistant. You did not write these lines.
        Caller: Phone caller: I am calling about the belt.
        Phone assistant: Phone AI: I can book a technician for Tuesday.
        Caller: Phone caller: Tuesday works.
        What was said or promised there, the company said and promised. Do not deny it or change it.
        """;

    // The call is already in the call's own copy, and it was not this chat's: one note, on neither side.
    [Fact]
    public async Task APhoneCallOnTheThreadIsOneNoteAndTheWebLinesStayTheCustomers()
    {
        var world = await World.OpenAsync(["catchup_phone"], through: 141);

        await world.CatchUpAsync(turnMessageId: 146);

        Assert.Equal([("user", "Web 1: my F80 belt slips."), ("system", PhoneCall)], await world.WordsAsync());
        Assert.Equal(146, await world.BookmarkAsync());
    }

    // With no bookmark the bot's lines go in as the AI's own; the phone assistant's must not.
    [Fact]
    public async Task WithNoBookmarkThePhoneAssistantsLinesAreNeverTakenAsTheAIs()
    {
        var world = await World.OpenAsync(["catchup_phone"], through: null);

        await world.CatchUpAsync(turnMessageId: 146);

        Assert.Equal(
            ["system", "user", "system"],
            (await world.WordsAsync()).Select(w => w.Role));
        Assert.StartsWith("While you were away, the customer phoned in", (await world.WordsAsync())[0].Text, StringComparison.Ordinal);
    }

    [Fact]
    public async Task FromABookmarkOnTheNewestPageTheStaffPartIsOneNoteAndTheVisitorAfterItStaysTheirs()
    {
        var world = await World.OpenAsync(["catchup_page1"], through: 140);

        var nextOrdinal = await world.CatchUpAsync();

        Assert.Equal([("system", StaffPhase), ("user", "Visitor 44")], await world.WordsAsync());

        Assert.Equal(2, nextOrdinal);
        Assert.Equal(TurnMessageId, await world.BookmarkAsync());
        Assert.Single(world.Wire.Requests);
    }

    [Fact]
    public async Task WhenTheCopyIsUpToDateNothingIsCopied()
    {
        var world = await World.OpenAsync(["catchup_page1"], through: 146);

        var nextOrdinal = await world.CatchUpAsync();

        Assert.Empty(await world.WordsAsync());
        Assert.Equal(0, nextOrdinal);
        Assert.Equal(TurnMessageId, await world.BookmarkAsync());
        Assert.Single(world.Wire.Requests);
    }

    [Fact]
    public async Task ABookmarkOnTheSecondPageIsReachedByPagingBack()
    {
        var world = await World.OpenAsync(["catchup_page1", "catchup_page2"], through: 120);

        await world.CatchUpAsync();

        Assert.Equal(
            [
                .. Enumerable.Range(21, 20).Where(i => i % 2 == 1).Select(i => ("user", $"Visitor {i}")),
                ("system", StaffPhase), ("user", "Visitor 44"),
            ],
            await world.WordsAsync());

        Assert.Equal(2, world.Wire.Requests.Count);
        Assert.EndsWith("/messages?before=126", world.Wire.Requests[1].Url);
        Assert.Equal(TurnMessageId, await world.BookmarkAsync());
    }

    [Fact]
    public async Task WithNoBookmarkTwoPagesAreReadBackAndTheBotsAnswersGoInAsTheAIs()
    {
        var world = await World.OpenAsync(["catchup_page1", "catchup_page2", "catchup_page3"], through: null);

        await world.CatchUpAsync();

        Assert.Equal(
            [
                .. Enumerable.Range(6, 35).Select(i => i % 2 == 0 ? ("assistant", $"Bot {i}") : ("user", $"Visitor {i}")),
                ("system", StaffPhase), ("user", "Visitor 44"),
            ],
            await world.WordsAsync());

        Assert.Equal(2, world.Wire.Requests.Count);
        Assert.Equal(TurnMessageId, await world.BookmarkAsync());
    }

    private sealed class World
    {
        private readonly InMemoryConversationStore _store = new();
        private readonly Conversations _conversations;
        private readonly string _conversationId = "test-cw-" + Guid.NewGuid().ToString("N");

        private World(ReplayingHandler wire)
        {
            _conversations = new Conversations(_store, blobs: null);
            Wire = wire;
        }

        public ReplayingHandler Wire { get; }

        public static async Task<World> OpenAsync(IReadOnlyList<string> pages, int? through)
        {
            var world = new World(Replay([.. pages]));

            await world._conversations.CreateAsync(world._conversationId, Cancel);

            if (through is { } id)
            {
                await world._conversations.SetCustomAsync(world._conversationId, ChatwootBookmark.Write(custom: null, id), Cancel);
            }

            return world;
        }

        public async Task<int> CatchUpAsync(int turnMessageId = TurnMessageId)
        {
            var messages = new VisitorMessages(Client(Wire), Options.Create(new DeskOptions { InboxIdentifier = Inbox }));

            var newest = await messages.ListAsync("probe-catchup-key", 19, before: null, Cancel);

            var copy = await _conversations.GetAsync(_conversationId, Cancel);

            return await new ChatwootCatchUp(messages, _conversations)
                .CatchUpAsync(copy!, new ChatwootIds(19, "probe-catchup-key"), turnMessageId, newest!, Cancel);
        }

        public Task<IReadOnlyList<ConversationMessage>> RowsAsync()
            => _store.ReadForSessionAsync(_conversationId, Cancel).AsTask();

        public async Task<IReadOnlyList<(string Role, string Text)>> WordsAsync()
            => [.. (await RowsAsync()).Select(r => (r.Content.Role.Value, r.Content.Text))];

        public async Task<int?> BookmarkAsync()
            => ChatwootBookmark.Read((await _conversations.GetAsync(_conversationId, Cancel))!.Custom);
    }
}
