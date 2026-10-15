using HubCore.Handoffs.Bot;
using HubCore.Tests.Desk;

using Microsoft.Extensions.DependencyInjection;

using Xunit;

using static HubCore.Tests.Desk.TestDesk;

namespace HubCore.Tests.Handoffs.Bot;

/// <summary>
/// Whether the office is open, from the Desk inbox's hours. <c>inbox_hours</c> is a live Chatwoot's:
/// <c>America/Chicago</c>, Monday to Friday 09:00 to 17:00, the weekend closed. Chicago is 5 hours behind UTC in
/// September. 2026-09-24 is a Thursday.
/// </summary>
public sealed class BusinessHoursToolTests
{
    [Fact]
    public async Task InsideTheHoursTheOfficeIsOpen()
    {
        var answer = await ReadAtAsync("inbox_hours", new DateTimeOffset(2026, 9, 24, 19, 5, 0, TimeSpan.Zero));

        Assert.Equal(new BusinessHoursAnswer(true, "America/Chicago", "Thursday 14:05", "09:00-17:00", NextOpening: null), answer);
    }

    [Fact]
    public async Task BeforeTheHoursTheOfficeOpensLaterToday()
    {
        var answer = await ReadAtAsync("inbox_hours", new DateTimeOffset(2026, 9, 25, 12, 0, 0, TimeSpan.Zero));

        Assert.Equal(new BusinessHoursAnswer(false, "America/Chicago", "Friday 07:00", "09:00-17:00", "Friday 2026-09-25 09:00"), answer);
    }

    [Fact]
    public async Task AfterTheHoursTheOfficeOpensTomorrow()
    {
        var answer = await ReadAtAsync("inbox_hours", new DateTimeOffset(2026, 9, 24, 23, 0, 0, TimeSpan.Zero));

        Assert.Equal(new BusinessHoursAnswer(false, "America/Chicago", "Thursday 18:00", "09:00-17:00", "Friday 2026-09-25 09:00"), answer);
    }

    [Fact]
    public async Task OnTheWeekendTheOfficeOpensOnMonday()
    {
        var answer = await ReadAtAsync("inbox_hours", new DateTimeOffset(2026, 9, 26, 17, 0, 0, TimeSpan.Zero));

        Assert.Equal(new BusinessHoursAnswer(false, "America/Chicago", "Saturday 12:00", "closed", "Monday 2026-09-28 09:00"), answer);
    }

    [Fact]
    public async Task AnInboxWithNoHoursIsAlwaysOpen()
    {
        var answer = await ReadAtAsync("inbox_no_hours", new DateTimeOffset(2026, 9, 26, 17, 0, 0, TimeSpan.Zero));

        Assert.Equal(new BusinessHoursAnswer(true, "UTC", "Saturday 17:00", "no hours set", NextOpening: null), answer);
    }

    [Fact]
    public async Task TheHoursAreReadFromChatwootOnceAndKept()
    {
        var wire = Replay("inbox_hours");
        await using var host = TestDeskHost.Start(wire, builder => builder.AddHandoffs(), now: new DateTimeOffset(2026, 9, 24, 19, 5, 0, TimeSpan.Zero));
        var tool = host.Get<BusinessHoursTool>();

        await tool.ReadAsync(Cancel);
        await tool.ReadAsync(Cancel);

        Assert.Equal("http://chatwoot.test/public/api/v1/inboxes/inbox-key", Assert.Single(wire.Requests).Url);
    }

    private static async Task<BusinessHoursAnswer> ReadAtAsync(string inbox, DateTimeOffset now)
    {
        await using var host = TestDeskHost.Start(Replay(inbox), builder => builder.AddHandoffs(), now);

        return await host.Get<BusinessHoursTool>().ReadAsync(Cancel);
    }
}
