using HubCore.Calls;
using HubCore.Handoffs.Bot;

using Xunit;

namespace HubCore.Tests.Handoffs.Bot;

/// <summary>The private note a handoff leaves, and what a later call reads back from it.</summary>
public sealed class HandoffNoteTests
{
    private const string Summary = "What they want\n- A technician visit";

    [Fact]
    public void AChatNoteIsTheHeadingThenTheSummary()
        => Assert.Equal("Handoff — web chat\n\nWhat they want\n- A technician visit", HandoffNote.ForChat($"  {Summary}\n"));

    [Fact]
    public void APhoneNoteNamesTheDepartment()
        => Assert.Equal("Handoff — phone, to sales\n\nWhat they want\n- A technician visit", HandoffNote.ForPhone("sales", Summary));

    [Fact]
    public void ANoteWithNoSummaryIsTheHeadingAlone()
        => Assert.Equal("Handoff — web chat", HandoffNote.ForChat(" "));

    [Theory]
    [InlineData("chat")]
    [InlineData("phone")]
    public void TheSummaryOfANoteIsEverythingAfterItsHeading(string channel)
    {
        var note = channel == "chat" ? HandoffNote.ForChat(Summary) : HandoffNote.ForPhone("service", Summary);

        Assert.Equal(Summary, HandoffNote.SummaryOf(note));
    }

    [Fact]
    public void ANoteWithNoSummaryHasNoBriefForTheNextCall()
        => Assert.Null(PhoneBrief.Of(HandoffNote.ForChat(string.Empty)));

    [Fact]
    public void TheBriefForTheNextCallIsTheLabelThenTheSummary()
        => Assert.Equal(PhoneBrief.Label + "\n\n" + Summary, PhoneBrief.Of(HandoffNote.ForPhone("sales", Summary)));
}
