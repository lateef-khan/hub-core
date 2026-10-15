namespace HubCore.Handoffs.Bot;

/// <summary>
/// What the Visitor is promised about the call back, who hears when they call, and how a conversation waits for the
/// call back, bound from the
/// <see cref="SectionName"/> section.
/// </summary>
public sealed class CallbackOptions
{
    /// <summary>The configuration section these are bound from.</summary>
    public const string SectionName = "Callback";

    /// <summary>
    /// When staff call back, in the company's own words, for example <c>within 2 hours, Mon-Fri 9-5</c>.
    /// It follows "We will call you at +1 201-555-0123". Empty says nothing about timing.
    /// </summary>
    public string? Promise { get; set; }

    /// <summary>
    /// The Chatwoot team mentioned in a ring note when the ringing line matches no member of staff
    /// and the conversation has no team. Empty mentions nobody.
    /// </summary>
    public int? FallbackTeamId { get; set; }

    /// <summary>The label on a Desk conversation that waits for a call back.</summary>
    public string Label { get; set; } = "callback";

    /// <summary>
    /// The Desk conversation's custom field that holds the number to call back, in E.164 form. Define it for
    /// conversations in the Desk, or Chatwoot drops the value.
    /// </summary>
    public string PhoneField { get; set; } = "callback_phone";
}
