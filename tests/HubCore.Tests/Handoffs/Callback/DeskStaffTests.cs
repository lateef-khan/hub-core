using HubCore.Handoffs.Callback;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;
using static HubCore.Tests.Handoffs.Callback.CallbackTestHost;

namespace HubCore.Tests.Handoffs.Callback;

/// <summary>Phone System line owner, then Person by email, then the Person's ready Desk link.</summary>
public sealed class DeskStaffTests
{
    private static readonly PhoneLine Line = new(DanasLine, PhoneLineState.Answered);

    // The Phone System spells the email in other letters than the Person directory does, on purpose.
    [Fact]
    public async Task TheLinesOwnerIsFoundByEmailInAnyCaseThroughTheirDeskLink()
    {
        await using var host = CallbackTestHost.Start(Replay((string?)null));
        host.LinkDana();

        var staff = await host.Get<DeskStaff>().FindAsync(Line, Cancel);

        Assert.Equal((3, "Dana Test", DanasEmail), (staff!.Id, staff.Name, staff.Email));
    }

    [Fact]
    public async Task ADeskLinkThatIsNotReadyIsNoOne()
    {
        await using var host = CallbackTestHost.Start(Replay((string?)null));
        host.LinkDana(ready: false);

        Assert.Null(await host.Get<DeskStaff>().FindAsync(Line, Cancel));
    }

    [Fact]
    public async Task AnOwnerWhoIsNoPersonIsNoOne()
    {
        await using var host = CallbackTestHost.Start(Replay((string?)null));
        host.Phone.LineOwners[DanasLine] = DanasEmail;

        Assert.Null(await host.Get<DeskStaff>().FindAsync(Line, Cancel));
    }

    [Fact]
    public async Task ALineWithNoOwnerIsNoOne()
    {
        await using var host = CallbackTestHost.Start(Replay((string?)null));
        host.LinkDana();
        host.Phone.LineOwners.Clear();

        Assert.Null(await host.Get<DeskStaff>().FindAsync(Line, Cancel));
    }
}
