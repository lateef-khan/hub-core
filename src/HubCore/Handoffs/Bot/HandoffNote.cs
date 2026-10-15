namespace HubCore.Handoffs.Bot;

/// <summary>
/// The private note a handoff leaves for staff: a heading that says where the handoff came from, then the model's
/// summary.
/// </summary>
internal static class HandoffNote
{
    /// <summary>What every handoff note starts with, which a phone call finds the note by.</summary>
    public const string Heading = "Handoff";

    /// <summary>Writes the note for a web chat handed to the team.</summary>
    /// <param name="summary">The model's summary.</param>
    /// <returns>The note's Markdown.</returns>
    public static string ForChat(string summary) => Write("web chat", summary);

    /// <summary>Writes the note for a phone call put through to a department.</summary>
    /// <param name="department">The department the call goes to.</param>
    /// <param name="summary">The model's summary.</param>
    /// <returns>The note's Markdown.</returns>
    public static string ForPhone(string department, string summary)
    {
        ArgumentException.ThrowIfNullOrWhiteSpace(department);

        return Write($"phone, to {department.Trim()}", summary);
    }

    /// <summary>The model's summary in a note this class wrote: everything after the heading line.</summary>
    /// <param name="note">The note's text.</param>
    /// <returns>The summary, or an empty string when the note has none.</returns>
    public static string SummaryOf(string note)
    {
        ArgumentNullException.ThrowIfNull(note);

        var end = note.IndexOf('\n', StringComparison.Ordinal);
        return end < 0 ? string.Empty : note[(end + 1)..].Trim();
    }

    private static string Write(string where, string? summary)
        => string.IsNullOrWhiteSpace(summary) ? $"{Heading} — {where}" : $"{Heading} — {where}\n\n{summary.Trim()}";
}
