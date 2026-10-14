namespace HubCore.Launcher;

/// <summary>Signs a Person in to one outside app from the Launcher, through their ready Linked user there.</summary>
public interface IHubAppSignIn
{
    /// <summary>The app, as <see cref="LinkedUser.App"/> spells it, such as <see cref="HubApps.Desk"/>.</summary>
    string App { get; }

    /// <summary>Makes a one-time link that signs the Linked user in to the app.</summary>
    /// <param name="linkedUser">The caller's own ready Linked user in <see cref="App"/>.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The link, or <see langword="null"/> when none can be made for this Linked user.</returns>
    Task<Uri?> SignInUrlAsync(LinkedUser linkedUser, CancellationToken cancellationToken);
}
