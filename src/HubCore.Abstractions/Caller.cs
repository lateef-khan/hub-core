namespace HubCore;

/// <summary>Whoever sends a request to the Hub: a Person or a Visitor.</summary>
/// <param name="Id">The Caller's stable id: a Person's id, or a Visitor's key.</param>
/// <param name="Email">The Person's email, when the Caller carries one.</param>
/// <param name="Name">The Person's display name, when the Caller carries one.</param>
/// <param name="Kind">Whether the Caller is a Person or a Visitor.</param>
public sealed record Caller(string Id, string? Email, string? Name, CallerKind Kind);
