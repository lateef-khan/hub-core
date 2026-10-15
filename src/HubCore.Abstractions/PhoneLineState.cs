namespace HubCore;

/// <summary>Where a staff line is in a call.</summary>
public enum PhoneLineState
{
    /// <summary>The phone on the line is ringing.</summary>
    Ringing,

    /// <summary>The line is in the call.</summary>
    Answered,

    /// <summary>The line has left the call.</summary>
    Ended,

    /// <summary>
    /// Any other state the Phone System reports, such as a line on hold or being transferred. A handler that cares
    /// only about ringing and answered lines leaves it alone.
    /// </summary>
    Other,
}
