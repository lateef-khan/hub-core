namespace HubCore.Access;

/// <summary>
/// Where a Person's access is cached. A host that knows a Person's ERP roles just changed removes the entry (or every entry,
/// by <see cref="Tag"/>) from the <c>HybridCache</c>, so the change shows at once instead of when the entry expires.
/// </summary>
public static class ErpAccessCache
{
    /// <summary>The tag every Person's cached access carries.</summary>
    public const string Tag = "hub:access";

    /// <summary>The cache key of one Person's access.</summary>
    /// <param name="personId">The Person id.</param>
    /// <returns>The key.</returns>
    public static string KeyOf(Guid personId) => $"hub:access:v1:{personId}";
}
