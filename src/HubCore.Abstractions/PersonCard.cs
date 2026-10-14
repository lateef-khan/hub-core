namespace HubCore;

/// <summary>What the Person directory knows about one Person.</summary>
/// <param name="Id">The Person's id, the same one <see cref="Caller.Id"/> carries.</param>
/// <param name="Name">The Person's display name.</param>
/// <param name="Email">The Person's email.</param>
public sealed record PersonCard(string Id, string Name, string Email);
