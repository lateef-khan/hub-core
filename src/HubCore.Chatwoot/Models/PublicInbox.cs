namespace HubCore.Chatwoot.Models;

/// <summary>An inbox, as its Public API shows it.</summary>
public sealed class PublicInbox
{
    /// <summary>The inbox's public identifier.</summary>
    public string? Identifier { get; init; }

    /// <summary>The inbox's name.</summary>
    public string? Name { get; init; }

    /// <summary>The IANA time zone the working hours are in.</summary>
    public string? Timezone { get; init; }

    /// <summary>Whether the inbox keeps working hours.</summary>
    public bool WorkingHoursEnabled { get; init; }

    /// <summary>The hours of each day of the week.</summary>
    public IReadOnlyList<WorkingHours> WorkingHours { get; init; } = [];
}
