namespace HubCore.Handoffs.Bot;

/// <summary>
/// Who hears when a caller rings, bound from the <see cref="SectionName"/> section.
/// </summary>
public sealed class CallbackOptions
{
    /// <summary>The configuration section these are bound from.</summary>
    public const string SectionName = "Callback";

    /// <summary>
    /// The Chatwoot team mentioned in a ring note when the ringing line matches no member of staff
    /// and the conversation has no team. Empty mentions nobody.
    /// </summary>
    public int? FallbackTeamId { get; set; }
}
