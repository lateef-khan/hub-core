namespace HubCore.Launcher;

/// <summary>
/// An outside app other than the Desk that a Person opens with their own Linked user there, such as the CRM or the
/// ERP. The Implementation registers the plugs it wants; <c>GET /v1/hub/{app}/open</c> signs a Person in to one.
/// </summary>
public interface ILinkedApp
{
    /// <summary>The app's short name, as <see cref="LinkedUser.App"/> spells it, such as <c>crm</c>.</summary>
    string App { get; }

    /// <summary>The app's label.</summary>
    string Name { get; }

    /// <summary>Where the app opens.</summary>
    string TileUrl { get; }

    /// <summary>
    /// The name shared by Linked apps whose users are one user in one outside app, such as two apps on one Frappe site,
    /// or <see langword="null"/> when this app's users are its own. <see cref="LinkPerson"/> turns that user off only
    /// when the Person has no Linked user left in any app of the group. Apps in one group must make users the same way.
    /// </summary>
    string? UserGroup => null;

    /// <summary>Makes a one-time link that signs the Linked user in to the app.</summary>
    /// <param name="linkedUser">The caller's own ready Linked user in <see cref="App"/>.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The link, or <see langword="null"/> when none can be made for this Linked user.</returns>
    Task<Uri?> SignInUrlAsync(LinkedUser linkedUser, CancellationToken cancellationToken);

    /// <summary>
    /// Makes the Person's user in the app, or adopts the user that already has <paramref name="email"/>: the Person
    /// proved that email when they signed in, so that user is theirs. Adopting a user that
    /// <see cref="RemoveUserAsync"/> turned off turns it back on, since the Person has just been given the app.
    /// </summary>
    /// <param name="name">The Person's full name.</param>
    /// <param name="email">The Person's email.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The user's id in the app, which becomes <see cref="LinkedUser.ExternalId"/>.</returns>
    /// <exception cref="HttpRequestException">The app refused the call.</exception>
    Task<string> CreateUserAsync(string name, string email, CancellationToken cancellationToken);

    /// <summary>
    /// Turns the user off in the app, so it can no longer sign in. Removing a user that is already off or gone is not
    /// an error.
    /// </summary>
    /// <param name="externalId">The user's id in the app.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>A task that ends when the app has turned the user off.</returns>
    /// <exception cref="HttpRequestException">The app refused the call.</exception>
    Task RemoveUserAsync(string externalId, CancellationToken cancellationToken);
}
