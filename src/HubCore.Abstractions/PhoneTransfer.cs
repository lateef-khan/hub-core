namespace HubCore;

/// <summary>The call an Agent asks the Phone System to put through.</summary>
/// <param name="ConversationId">The Agent's conversation the call carries.</param>
/// <param name="Headers">
/// The call's own transport headers, such as SIP headers, by name, case-insensitive. The Phone System
/// finds its own id for the call here.
/// </param>
public sealed record PhoneTransfer(string ConversationId, IReadOnlyDictionary<string, string> Headers);
