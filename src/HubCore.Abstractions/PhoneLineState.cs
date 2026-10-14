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
}
