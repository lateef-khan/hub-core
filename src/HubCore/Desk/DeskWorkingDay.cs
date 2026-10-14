using HubCore.Chatwoot.Models;

namespace HubCore.Desk;

/// <summary>One day of the Desk inbox's working hours, in the inbox's time zone.</summary>
/// <param name="Day">The day of the week.</param>
/// <param name="ClosedAllDay">Whether the office is closed all day.</param>
/// <param name="OpenAllDay">Whether the office is open all day.</param>
/// <param name="Opens">When the office opens, on a day that is neither.</param>
/// <param name="Closes">When the office closes, on a day that is neither.</param>
internal sealed record DeskWorkingDay(DayOfWeek Day, bool ClosedAllDay, bool OpenAllDay, TimeOnly? Opens, TimeOnly? Closes)
{
    /// <summary>Reads a day as Chatwoot shows it.</summary>
    /// <param name="hours">The day.</param>
    /// <returns>The day.</returns>
    public static DeskWorkingDay Of(WorkingHours hours)
    {
        ArgumentNullException.ThrowIfNull(hours);

        return new DeskWorkingDay(
            (DayOfWeek)hours.DayOfWeek,
            hours.ClosedAllDay,
            hours.OpenAllDay,
            TimeOf(hours.OpenHour, hours.OpenMinutes),
            TimeOf(hours.CloseHour, hours.CloseMinutes));
    }

    /// <summary>An hour of 24 or more reads as the end of the day.</summary>
    private static TimeOnly? TimeOf(int? hour, int? minutes)
        => hour switch
        {
            null => null,
            >= 24 => TimeOnly.MaxValue,
            { } h => new TimeOnly(h, minutes ?? 0),
        };
}
