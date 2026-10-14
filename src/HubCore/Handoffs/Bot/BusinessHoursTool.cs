using System.Globalization;

using HubCore.Desk;

using Microsoft.Extensions.Caching.Hybrid;

namespace HubCore.Handoffs.Bot;

/// <summary>
/// Whether the office is open, read from the Desk inbox's working hours. The hours
/// are kept for <see cref="Lifetime"/>; whether it is open is worked out on every call.
/// </summary>
internal sealed class BusinessHoursTool(DeskInbox inbox, HybridCache cache, TimeProvider clock)
{
    /// <summary>How long the inbox's hours are kept.</summary>
    public static readonly TimeSpan Lifetime = TimeSpan.FromMinutes(5);

    private const string Key = "hub:desk:inbox";

    private static readonly HybridCacheEntryOptions Keep = new() { Expiration = Lifetime, LocalCacheExpiration = Lifetime };

    /// <summary>Reads the hours and says whether the office is open now.</summary>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>Open or not, today's hours, and the next opening.</returns>
    public async Task<BusinessHoursAnswer> ReadAsync(CancellationToken cancellationToken)
    {
        var hours = await cache
            .GetOrCreateAsync(Key, inbox, static (desk, token) => new ValueTask<DeskInboxHours>(desk.HoursAsync(token)), Keep, cancellationToken: cancellationToken)
            .ConfigureAwait(false);

        return At(hours, clock.GetUtcNow());
    }

    /// <summary>Whether the office is open at a moment, and when it next opens.</summary>
    /// <param name="hours">The inbox's hours.</param>
    /// <param name="now">The moment.</param>
    /// <returns>The answer, in the office's local time.</returns>
    public static BusinessHoursAnswer At(DeskInboxHours hours, DateTimeOffset now)
    {
        ArgumentNullException.ThrowIfNull(hours);

        var zone = TimeZoneInfo.TryFindSystemTimeZoneById(hours.TimeZone, out var found) ? found : TimeZoneInfo.Utc;
        var local = TimeZoneInfo.ConvertTime(now, zone);
        var time = TimeOnly.FromDateTime(local.DateTime);
        var nowText = local.ToString("dddd HH:mm", CultureInfo.InvariantCulture);

        if (!hours.WorkingHoursEnabled)
        {
            return new BusinessHoursAnswer(true, zone.Id, nowText, "no hours set", NextOpening: null);
        }

        var today = DayOf(hours, local.DayOfWeek);
        var open = today is { ClosedAllDay: false }
            && (today.OpenAllDay || (today.Opens <= time && time < today.Closes));

        return new BusinessHoursAnswer(
            open,
            zone.Id,
            nowText,
            HoursOf(today),
            open ? null : NextOpening(hours, DateOnly.FromDateTime(local.DateTime), time));
    }

    /// <summary>The first opening after <paramref name="time"/> on <paramref name="date"/>, looking a week ahead.</summary>
    private static string? NextOpening(DeskInboxHours week, DateOnly date, TimeOnly time)
    {
        for (var ahead = 0; ahead <= 7; ahead++)
        {
            var day = date.AddDays(ahead);

            if (DayOf(week, day.DayOfWeek) is not { ClosedAllDay: false } hours
                || (hours.OpenAllDay ? TimeOnly.MinValue : hours.Opens) is not { } opens
                || (ahead == 0 && opens <= time))
            {
                continue;
            }

            return day.ToDateTime(opens).ToString("dddd yyyy-MM-dd HH:mm", CultureInfo.InvariantCulture);
        }

        return null;
    }

    private static DeskWorkingDay? DayOf(DeskInboxHours hours, DayOfWeek day)
        => hours.WorkingHours.FirstOrDefault(d => d.Day == day);

    private static string HoursOf(DeskWorkingDay? day)
        => day switch
        {
            null or { ClosedAllDay: true } => "closed",
            { OpenAllDay: true } => "open all day",
            { Opens: { } opens, Closes: { } closes } => string.Create(CultureInfo.InvariantCulture, $"{opens:HH:mm}-{closes:HH:mm}"),
            _ => "closed",
        };
}
