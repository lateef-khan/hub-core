namespace HubCore;

/// <summary>
/// Keeps Linked users. A Person has at most one Linked user per app, and one app user belongs to at
/// most one Person.
/// </summary>
public interface ILinkedUserStore
{
    /// <summary>Reads a Person's Linked user in one app.</summary>
    /// <param name="personId">The Person's id.</param>
    /// <param name="app">The outside app.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The Linked user, or <see langword="null"/> when there is none.</returns>
    Task<LinkedUser?> GetAsync(string personId, string app, CancellationToken cancellationToken);

    /// <summary>Lists a Person's Linked users in every app.</summary>
    /// <param name="personId">The Person's id.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The Linked users, empty when there are none.</returns>
    Task<IReadOnlyList<LinkedUser>> ListAsync(string personId, CancellationToken cancellationToken);

    /// <summary>Finds the Linked user that holds an app's user id.</summary>
    /// <param name="app">The outside app.</param>
    /// <param name="externalId">The user's id in that app.</param>
    /// <param name="cancellationToken">Cancels the read.</param>
    /// <returns>The Linked user, or <see langword="null"/> when no Person holds that id.</returns>
    Task<LinkedUser?> FindByExternalIdAsync(string app, string externalId, CancellationToken cancellationToken);

    /// <summary>Adds or replaces the Person's Linked user in its app.</summary>
    /// <param name="linkedUser">The Linked user.</param>
    /// <param name="cancellationToken">Cancels the write.</param>
    /// <returns>
    /// <see cref="LinkResult.Saved"/>, or <see cref="LinkResult.TakenByAnotherPerson"/> when another
    /// Person holds the same app user id.
    /// </returns>
    Task<LinkResult> SaveAsync(LinkedUser linkedUser, CancellationToken cancellationToken);

    /// <summary>Removes a Person's Linked user in one app. Removing one that is not there does nothing.</summary>
    /// <param name="personId">The Person's id.</param>
    /// <param name="app">The outside app.</param>
    /// <param name="cancellationToken">Cancels the write.</param>
    /// <returns>A task that completes when the Linked user is gone.</returns>
    Task DeleteAsync(string personId, string app, CancellationToken cancellationToken);
}
