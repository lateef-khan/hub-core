namespace HubCore.Threads;

/// <summary>
/// Turns a signed-in Person into the opaque key <c>conversation_principal</c> is filed under.
/// </summary>
internal static class ThreadOwnerKey
{
    /// <summary>What a Person's key starts with, so it can never collide with a Visitor's.</summary>
    public const string Prefix = "user:";

    /// <summary>Reads the key one Person's threads are filed under.</summary>
    /// <param name="caller">Who the request is, as the Caller reader read them.</param>
    /// <returns>The key, or <see langword="null"/> for a Visitor and for nobody: threads are for signed-in Persons.</returns>
    public static string? Of(Caller? caller)
        => caller is { Kind: CallerKind.Person } person ? Prefix + person.Id : null;

    /// <summary>Reads the key of whoever the request is, with the Caller reader of this request.</summary>
    /// <param name="services">The request's services, which hold the Caller reader.</param>
    /// <param name="user">The request's principal.</param>
    /// <returns>The key, or <see langword="null"/> when the request is not a signed-in Person.</returns>
    public static string? Of(IServiceProvider services, System.Security.Claims.ClaimsPrincipal? user)
        => user is null ? null : Of(services.GetRequiredService<ICallerReader>().Read(user));
}
