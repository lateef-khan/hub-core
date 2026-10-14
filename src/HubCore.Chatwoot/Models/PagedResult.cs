namespace HubCore.Chatwoot.Models;

/// <summary>
/// One page of a paged list. Callers loop on the page number until <see cref="Items"/> is empty or
/// <see cref="HasMore"/> is <see langword="false"/>.
/// </summary>
/// <typeparam name="T">The item type.</typeparam>
public sealed class PagedResult<T>
{
    /// <summary>The items on this page.</summary>
    public IReadOnlyList<T> Items { get; init; } = [];

    /// <summary>This page's number, from 1.</summary>
    public int Page { get; init; }

    /// <summary>
    /// Whether a later page holds more, when Chatwoot says; <see langword="null"/> when the endpoint
    /// does not tell.
    /// </summary>
    public bool? HasMore { get; init; }

    /// <summary>
    /// How many items match on every page, when Chatwoot says; <see langword="null"/> when the endpoint
    /// does not tell.
    /// </summary>
    public int? TotalCount { get; init; }
}
