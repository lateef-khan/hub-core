namespace HubCore.Handoffs.Bot;

/// <summary>What the model passes to <c>request_human</c>.</summary>
/// <param name="TeamId">The team to hand to, or nothing when no team fits.</param>
/// <param name="ContactFields">The contact fields the chat answered, by key.</param>
/// <param name="Summary">What staff read before they reply.</param>
internal sealed record HumanRequest(
    int? TeamId,
    IReadOnlyDictionary<string, string>? ContactFields,
    string Summary);
