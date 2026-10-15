using System.Globalization;

using AgentCore.Domain.Audit;

using HubCore.Handoffs.Model;

namespace HubCore.Calls;

/// <summary>The private notes that frame an AI phone call in its thread, so staff see where the call starts and ends.</summary>
internal sealed class CallNotes(VisitorPhone phone)
{
    public const string TransferFailedCause = "transfer_failed";

    /// <summary>The note at the start of a call.</summary>
    /// <param name="from">The caller's number as the phone vendor gave it, or <see langword="null"/>.</param>
    /// <returns>The note.</returns>
    public string Started(string? from)
        => "📞 AI phone call from " + (phone.TryRead(from, out var e164) ? phone.Display(e164) : "an unknown number");

    /// <summary>The note at the end of a call.</summary>
    /// <param name="seconds">How long the call lasted.</param>
    /// <param name="reason">Why it ended.</param>
    /// <param name="cause">The phone vendor's word for it, or <see langword="null"/>.</param>
    /// <returns>The note.</returns>
    public static string Ended(double seconds, ConversationEndReason reason, string? cause)
        => $"📞 AI phone call ended after {Length(seconds)}: {Why(reason, cause)}.";

    private static string Length(double seconds)
    {
        var whole = (int)Math.Round(seconds, MidpointRounding.AwayFromZero);
        return whole < 60
            ? string.Create(CultureInfo.InvariantCulture, $"{whole} s")
            : string.Create(CultureInfo.InvariantCulture, $"{whole / 60} min {whole % 60} s");
    }

    // AgentCore's causes are its own words; only the one staff must act on gets a sentence of its own.
    private static string Why(ConversationEndReason reason, string? cause) => reason switch
    {
        ConversationEndReason.CallerHungUp => "the caller hung up",
        ConversationEndReason.AgentCompleted => "the AI ended the call",
        ConversationEndReason.TransferredToHuman => "transferred to staff",
        ConversationEndReason.Faulted when cause == TransferFailedCause => "the transfer to staff failed",
        ConversationEndReason.Faulted => "the call failed",
        _ => "it ended",
    };
}
