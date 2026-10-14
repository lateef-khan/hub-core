namespace HubCore;

/// <summary>One staff phone line in a call.</summary>
/// <param name="LineId">The line's id, which <see cref="IPhoneSystem.FindLineOwnerEmailAsync"/> finds the owner by.</param>
/// <param name="State">Where the line is in the call.</param>
public sealed record PhoneLine(string LineId, PhoneLineState State);
