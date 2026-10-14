namespace HubCore.Chatwoot.Models;

/// <summary>One day of an inbox's working hours, in the inbox's time zone.</summary>
public sealed class WorkingHours
{
    /// <summary>The day, 0 for Sunday to 6 for Saturday.</summary>
    public int DayOfWeek { get; init; }

    /// <summary>Whether the inbox is closed all day.</summary>
    public bool ClosedAllDay { get; init; }

    /// <summary>Whether the inbox is open all day.</summary>
    public bool OpenAllDay { get; init; }

    /// <summary>The hour it opens, or <see langword="null"/> on a day closed or open all day.</summary>
    public int? OpenHour { get; init; }

    /// <summary>The minute it opens.</summary>
    public int? OpenMinutes { get; init; }

    /// <summary>The hour it closes; 24 or more is the end of the day.</summary>
    public int? CloseHour { get; init; }

    /// <summary>The minute it closes.</summary>
    public int? CloseMinutes { get; init; }
}
