using HubCore.Desk;

namespace HubCore.Handoffs.Bot;

/// <summary>
/// The private note a handoff leaves for staff: how to reach the person, and then the model's
/// summary. The phone and email are always in it: the phone is never saved on the contact, and an
/// email Chatwoot refused is nowhere else.
/// </summary>
internal static class HandoffNote
{
    /// <summary>The first line of every handoff note, which a phone call finds the note by.</summary>
    public const string Heading = "Call back";

    /// <summary>Writes the note.</summary>
    /// <param name="phone">The phone line, from <see cref="Line(string?, string?)"/>.</param>
    /// <param name="email">The email line, from <see cref="Line(string?, string?)"/>.</param>
    /// <param name="summary">The model's summary.</param>
    /// <returns>The note's Markdown.</returns>
    public static string Write(string phone, string email, string summary)
        => $"{Heading}\n- Phone: {phone}\n- Email: {email}\n\n{summary.Trim()}";

    /// <summary>The model's summary in a note <see cref="Write"/> made: everything after the contact lines.</summary>
    /// <param name="note">The note's text.</param>
    /// <returns>The summary, or the whole note when it has no contact lines.</returns>
    public static string SummaryOf(string note)
    {
        ArgumentNullException.ThrowIfNull(note);

        var gap = note.IndexOf("\n\n", StringComparison.Ordinal);
        return gap < 0 ? note.Trim() : note[(gap + 2)..].Trim();
    }

    /// <summary>One way to reach the person that is not saved on the contact.</summary>
    /// <param name="given">What the model passed.</param>
    /// <param name="shown">The checked value as staff read it, or <see langword="null"/> when it is not valid.</param>
    /// <returns>The line.</returns>
    public static string Line(string? given, string? shown)
    {
        if (string.IsNullOrWhiteSpace(given))
        {
            return "none given";
        }

        return shown ?? $"{given.Trim()} (not valid)";
    }

    /// <summary>One way to reach the person, and what became of it on the contact.</summary>
    /// <param name="given">What the model passed.</param>
    /// <param name="shown">The checked value as staff read it, or <see langword="null"/> when it is not valid.</param>
    /// <param name="update">What Chatwoot did with it, or <see langword="null"/> when Chatwoot did not answer.</param>
    /// <returns>The line.</returns>
    public static string Line(string? given, string? shown, DeskContactUpdate? update)
    {
        if (string.IsNullOrWhiteSpace(given) || shown is null)
        {
            return Line(given, shown);
        }

        return update switch
        {
            { WasSaved: true } => $"{shown} (saved on the contact)",
            { Refusal: { } refusal } => $"{shown} (not saved: {refusal})",
            _ => $"{shown} (not saved: Chatwoot did not answer)",
        };
    }
}
