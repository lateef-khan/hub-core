namespace HubCore.ErpSignIn;

/// <summary>What the Desk sweep checks, and how often.</summary>
public sealed class DeskSweepOptions
{
    /// <summary>The configuration section these are bound from. <see cref="Role"/> is set in code, by the host.</summary>
    public const string SectionName = "Desk:Sweep";

    /// <summary>The ERP role that gives Desk access. Hub Core defines no permission model (ADR 0002): the host names it.</summary>
    public string Role { get; set; } = string.Empty;

    /// <summary>How long to wait between sweeps. The first sweep runs when the host starts.</summary>
    public TimeSpan Interval { get; set; } = TimeSpan.FromMinutes(5);
}
