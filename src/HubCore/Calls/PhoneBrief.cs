using HubCore.Handoffs.Bot;

namespace HubCore.Calls;

/// <summary>
/// What the agent is told about a caller's earlier handoff. A call's topic is unknown, and a number can be typed or
/// spoofed by someone else, so the brief tells the agent to ask before it uses any of it.
/// </summary>
internal static class PhoneBrief
{
    /// <summary>The label and the rules in front of the summary.</summary>
    public const string Label =
        "A staff note from this caller's earlier chat or call, for context only. It may not be why they are calling: ask what"
        + " the call is about. Do not repeat any detail from it until the caller confirms the call is about it.";

    /// <summary>Writes the brief from a handoff note.</summary>
    /// <param name="handoffNote">A note <see cref="HandoffNote"/> wrote, or <see langword="null"/> for none.</param>
    /// <returns>The brief, or <see langword="null"/> when there is no note or it holds no summary.</returns>
    public static string? Of(string? handoffNote)
        => handoffNote is not null && HandoffNote.SummaryOf(handoffNote) is { Length: > 0 } summary ? Label + "\n\n" + summary : null;
}
