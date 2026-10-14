namespace HubCore;

/// <summary>What one call event from the Phone System says about a call.</summary>
/// <param name="CallId">The call's id, the same on every event of one call.</param>
/// <param name="Direction">Which way the call goes.</param>
/// <param name="OutsideNumber">The caller of an inbound call or the callee of an outbound one, in E.164.</param>
/// <param name="Lines">The staff lines in the call now. A ring group rings several at once.</param>
public sealed record PhoneCall(string CallId, PhoneDirection Direction, string? OutsideNumber, IReadOnlyList<PhoneLine> Lines);
