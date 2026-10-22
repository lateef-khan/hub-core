using System.Net;

using HubCore.Feedback;

using Xunit;

namespace HubCore.Tests.Threads;

/// <summary>The thumbs under an answer, over the wire, against a fake store.</summary>
public sealed class FeedbackEndpointTests
{
    private const string Settings = "/v1/feedback";

    private static string Vote(string remoteId, string messageId = "msg-1") => $"/v1/threads/{remoteId}/feedback/{messageId}";

    private static string Votes(string remoteId) => $"/v1/threads/{remoteId}/feedback";

    private static object Down(string[]? reasons = null, string? note = null) => new
    {
        rating = "down",
        reasons = reasons ?? ["Wrong part"],
        note,
        question = "Which belt fits the F63?",
        answer = "Use belt 123.",
        sources = new[] { new { title = "F63 service manual", locator = (string?)"p.27" }, new { title = "Parts list", locator = (string?)null } },
    };

    [Fact]
    public async Task WithNoStoreRegisteredNoFeedbackRouteIsMapped()
    {
        await using var world = await ThreadWorld.StartAsync();
        var remoteId = await world.Owner.CreateThreadAsync();

        Assert.Equal(HttpStatusCode.NotFound, (await world.Owner.GetAsync(Settings)).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await world.Owner.GetAsync(Votes(remoteId))).StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, (await world.Owner.PutAsync(Vote(remoteId), Down())).StatusCode);
    }

    [Fact]
    public async Task WithAStoreTheSettingsTellTheChatWhatAVoteMayCarry()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);

        var settings = await (await world.Owner.GetAsync(Settings)).ReadAsync<FeedbackSettings>();

        Assert.Equal(FeedbackSettings.Limits, settings);
    }

    [Fact]
    public async Task AThumbsDownIsKeptWithEverythingAboutTheAnswer()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();

        var response = await world.Owner.PutAsync(Vote(remoteId), Down(["Wrong part", "Missing info"], "  It is the 6mm belt.  "));

        Assert.Equal(HttpStatusCode.NoContent, response.StatusCode);
        var kept = Assert.Single(world.Feedback!.All);
        Assert.Equal(ThreadWorld.OwnerSubject, kept.User.Id);
        Assert.Equal(remoteId, kept.ThreadId);
        Assert.Equal("msg-1", kept.MessageId);
        Assert.Equal(AnswerRating.Down, kept.Rating);
        Assert.Equal(["Wrong part", "Missing info"], kept.Reasons);
        Assert.Equal("It is the 6mm belt.", kept.Note);
        Assert.Equal("Which belt fits the F63?", kept.Question);
        Assert.Equal("Use belt 123.", kept.Answer);
        Assert.Equal([new AnswerSource("F63 service manual", "p.27"), new AnswerSource("Parts list", null)], kept.Sources);
    }

    [Fact]
    public async Task ChangingAVoteReplacesIt()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();
        await world.Owner.PutAsync(Vote(remoteId), Down());

        await world.Owner.PutAsync(Vote(remoteId), new { rating = "up", question = "Which belt fits the F63?", answer = "Use belt 123." });

        var kept = Assert.Single(world.Feedback!.All);
        Assert.Equal(AnswerRating.Up, kept.Rating);
        Assert.Empty(kept.Reasons);
        Assert.Null(kept.Note);
    }

    [Fact]
    public async Task ClearingAVoteTakesItBack()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();
        await world.Owner.PutAsync(Vote(remoteId), Down());

        var response = await world.Owner.DeleteAsync(Vote(remoteId));

        Assert.Equal(HttpStatusCode.NoContent, response.StatusCode);
        Assert.Empty(world.Feedback!.All);
    }

    [Fact]
    public async Task APersonGetsTheirOwnVotesBackAndNobodyElses()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();
        await world.Owner.PutAsync(Vote(remoteId, "msg-1"), Down(["Wrong answer"], "No"));
        await world.Owner.PutAsync(Vote(remoteId, "msg-2"), new { rating = "up", question = "q", answer = "a" });

        var votes = (await (await world.Owner.GetAsync(Votes(remoteId))).ReadAsync<FeedbackVotes>()).Votes;

        var ordered = votes.OrderBy(v => v.MessageId).ToList();
        Assert.Equal(2, ordered.Count);
        Assert.Equal(("msg-1", "down", "No"), (ordered[0].MessageId, ordered[0].Rating, ordered[0].Note));
        Assert.Equal(["Wrong answer"], ordered[0].Reasons);
        Assert.Equal(("msg-2", "up", null), (ordered[1].MessageId, ordered[1].Rating, ordered[1].Note));
        Assert.Empty(ordered[1].Reasons);
        Assert.Equal(HttpStatusCode.NotFound, (await world.Stranger.GetAsync(Votes(remoteId))).StatusCode);
    }

    [Fact]
    public async Task AStrangerCannotVoteInSomebodyElsesThread()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();

        var voted = await world.Stranger.PutAsync(Vote(remoteId), Down());
        var cleared = await world.Stranger.DeleteAsync(Vote(remoteId));

        Assert.Equal(HttpStatusCode.NotFound, voted.StatusCode);
        Assert.Equal(HttpStatusCode.NotFound, cleared.StatusCode);
        Assert.Empty(world.Feedback!.All);
    }

    [Fact]
    public async Task OnlyASignedInPersonMayVote()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();

        Assert.Equal(HttpStatusCode.Unauthorized, (await world.Anonymous.PutAsync(Vote(remoteId), Down())).StatusCode);
        Assert.Equal(HttpStatusCode.Unauthorized, (await world.Visitor.PutAsync(Vote(remoteId), Down())).StatusCode);
        Assert.Empty(world.Feedback!.All);
    }

    [Theory]
    [InlineData("maybe")]
    [InlineData("")]
    public async Task ARatingThatIsNotUpOrDownIsRefused(string rating)
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();

        var response = await world.Owner.PutAsync(Vote(remoteId), new { rating, question = "q", answer = "a" });

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Empty(world.Feedback!.All);
    }

    [Fact]
    public async Task ANoteOverTheLimitIsRefused()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();
        var limit = FeedbackSettings.Limits.NoteMaxLength;

        var over = await world.Owner.PutAsync(Vote(remoteId), Down(note: new string('x', limit + 1)));
        var at = await world.Owner.PutAsync(Vote(remoteId), Down(note: new string('x', limit)));

        Assert.Equal(HttpStatusCode.BadRequest, over.StatusCode);
        Assert.Equal(HttpStatusCode.NoContent, at.StatusCode);
    }

    [Fact]
    public async Task TooManyReasonsOrABlankOrLongOneIsRefused()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();
        var limits = FeedbackSettings.Limits;

        var many = await world.Owner.PutAsync(Vote(remoteId), Down(reasons: [.. Enumerable.Repeat("Wrong part", limits.MaxReasons + 1)]));
        var blank = await world.Owner.PutAsync(Vote(remoteId), Down(reasons: [" "]));
        var longReason = await world.Owner.PutAsync(Vote(remoteId), Down(reasons: [new string('x', limits.ReasonMaxLength + 1)]));

        Assert.All([many, blank, longReason], r => Assert.Equal(HttpStatusCode.BadRequest, r.StatusCode));
        Assert.Empty(world.Feedback!.All);
    }

    [Fact]
    public async Task AQuestionAnswerOrSourceListOverTheLimitIsRefused()
    {
        await using var world = await ThreadWorld.StartAsync(withFeedback: true);
        var remoteId = await world.Owner.CreateThreadAsync();
        var limits = FeedbackSettings.Limits;

        var question = await world.Owner.PutAsync(Vote(remoteId), new { rating = "up", question = new string('q', limits.QuestionMaxLength + 1), answer = "a" });
        var answer = await world.Owner.PutAsync(Vote(remoteId), new { rating = "up", question = "q", answer = new string('a', limits.AnswerMaxLength + 1) });
        var sources = await world.Owner.PutAsync(Vote(remoteId), new
        {
            rating = "up",
            question = "q",
            answer = "a",
            sources = Enumerable.Repeat(new { title = "t", locator = "p.1" }, limits.MaxSources + 1),
        });

        var sourceTitle = await world.Owner.PutAsync(Vote(remoteId), new
        {
            rating = "up",
            question = "q",
            answer = "a",
            sources = new[] { new { title = new string('t', limits.SourceTextMaxLength + 1), locator = "p.1" } },
        });

        Assert.All([question, answer, sources, sourceTitle], r => Assert.Equal(HttpStatusCode.BadRequest, r.StatusCode));
        Assert.Empty(world.Feedback!.All);
    }
}
