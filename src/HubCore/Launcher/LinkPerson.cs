using System.Globalization;

using HubCore.Desk;

namespace HubCore.Launcher;

/// <summary>
/// Makes a Person a user of the Desk or of a Linked app and records the Linked user, or turns a Linked app's user off:
/// the calls behind "give this Person the Desk" or "give this Person the CRM" in the Implementation's settings.
/// </summary>
public sealed class LinkPerson
{
    private readonly ILinkedUserStore links;
    private readonly IPersonDirectory people;
    private readonly DeskUsers deskUsers;
    private readonly DeskAlerts alerts;
    private readonly IEnumerable<ILinkedApp> linkedApps;

    internal LinkPerson(ILinkedUserStore links, IPersonDirectory people, DeskUsers deskUsers, DeskAlerts alerts, IEnumerable<ILinkedApp> linkedApps)
    {
        this.links = links;
        this.people = people;
        this.deskUsers = deskUsers;
        this.alerts = alerts;
        this.linkedApps = linkedApps;
    }

    /// <summary>
    /// Makes <paramref name="app"/>'s user for a Person and records the Linked user, or finishes a make that an earlier
    /// attempt left half done. A user the app already has under the Person's email is adopted.
    /// </summary>
    /// <param name="personId">The Person's id.</param>
    /// <param name="app"><see cref="HubApps.Desk"/> or an added <see cref="ILinkedApp.App"/>.</param>
    /// <param name="cancellationToken">Cancels the wait.</param>
    /// <returns><see cref="LinkState.Ready"/>, since this only returns once the Linked user is ready.</returns>
    /// <exception cref="KeyNotFoundException">No Person has <paramref name="personId"/>.</exception>
    /// <exception cref="ArgumentOutOfRangeException"><paramref name="app"/> is neither the Desk nor an added Linked app.</exception>
    /// <exception cref="InvalidOperationException">The app's user is another Person's Linked user.</exception>
    /// <exception cref="HttpRequestException">
    /// The app refused a call, such as a <c>ChatwootApiException</c> from the Desk, with the status and what the app
    /// said.
    /// </exception>
    public Task<LinkState> RunAsync(string personId, string app, CancellationToken cancellationToken)
    {
        ArgumentException.ThrowIfNullOrEmpty(personId);

        return app == HubApps.Desk
            ? DeskAsync(personId, cancellationToken)
            : LinkedAppAsync(personId, LinkedApp(app), cancellationToken);
    }

    /// <summary>
    /// Turns the Person's user off in a Linked app, then deletes the Linked user. When the Person still has a Linked user
    /// to the same user in another app of the same <see cref="ILinkedApp.UserGroup"/>, the user is shared and stays on;
    /// only the Linked user goes. A Person with no Linked user there is left alone, so a second call is not an error. When the app
    /// refuses, the Linked user stays, for a retry.
    /// </summary>
    /// <param name="personId">The Person's id.</param>
    /// <param name="app">An added <see cref="ILinkedApp.App"/>.</param>
    /// <param name="cancellationToken">Cancels the wait.</param>
    /// <returns>A task that ends when the Linked user is gone.</returns>
    /// <exception cref="ArgumentOutOfRangeException"><paramref name="app"/> is not an added Linked app.</exception>
    /// <exception cref="HttpRequestException">The app refused the call.</exception>
    public async Task UnlinkAsync(string personId, string app, CancellationToken cancellationToken)
    {
        ArgumentException.ThrowIfNullOrEmpty(personId);

        var linkedApp = LinkedApp(app);

        if (await links.GetAsync(personId, linkedApp.App, cancellationToken).ConfigureAwait(false) is not { } link)
        {
            return;
        }

        if (!await SharesUserAsync(link, linkedApp, cancellationToken).ConfigureAwait(false))
        {
            await linkedApp.RemoveUserAsync(link.ExternalId, cancellationToken).ConfigureAwait(false);
        }

        await links.DeleteAsync(personId, linkedApp.App, cancellationToken).ConfigureAwait(false);
    }

    /// <summary>
    /// Puts a Person whose Desk Linked user exists back in the account and the inbox. Unlike <see cref="RunAsync"/> it
    /// never makes a Desk user or a Linked user: a Linked user removed while the Desk calls ran stays removed (the Desk
    /// user is then in the account, and the caller takes it out).
    /// </summary>
    /// <param name="personId">The Person's id.</param>
    /// <param name="cancellationToken">Cancels the wait.</param>
    /// <returns>
    /// <see langword="false"/> when the Person has no Desk Linked user, before the Desk calls or after them.
    /// </returns>
    /// <exception cref="HttpRequestException">The Desk refused a call.</exception>
    public async Task<bool> RejoinDeskAsync(string personId, CancellationToken cancellationToken)
    {
        ArgumentException.ThrowIfNullOrEmpty(personId);

        if (await links.GetAsync(personId, HubApps.Desk, cancellationToken).ConfigureAwait(false) is not { } link)
        {
            return false;
        }

        await JoinDeskAsync(link, cancellationToken).ConfigureAwait(false);

        if (await links.GetAsync(personId, HubApps.Desk, cancellationToken).ConfigureAwait(false) is not { } current
            || current.ExternalId != link.ExternalId)
        {
            return false;
        }

        await SaveAsync(current with { Ready = true }, cancellationToken).ConfigureAwait(false);

        return true;
    }

    /// <summary>Desk make order: resumes at whichever step did not finish.</summary>
    private async Task<LinkState> DeskAsync(string personId, CancellationToken cancellationToken)
    {
        var link = await links.GetAsync(personId, HubApps.Desk, cancellationToken).ConfigureAwait(false);

        if (link is { Ready: true })
        {
            return LinkState.Ready;
        }

        link ??= await CreateDeskUserAsync(personId, cancellationToken).ConfigureAwait(false);

        await FinishDeskAsync(link, cancellationToken).ConfigureAwait(false);

        return LinkState.Ready;
    }

    private async Task FinishDeskAsync(LinkedUser link, CancellationToken cancellationToken)
    {
        await JoinDeskAsync(link, cancellationToken).ConfigureAwait(false);

        await SaveAsync(link with { Ready = true }, cancellationToken).ConfigureAwait(false);
    }

    private async Task JoinDeskAsync(LinkedUser link, CancellationToken cancellationToken)
    {
        var userId = int.Parse(link.ExternalId, NumberStyles.None, CultureInfo.InvariantCulture);

        if (!await deskUsers.IsInAccountAsync(userId, cancellationToken).ConfigureAwait(false))
        {
            await deskUsers.JoinAccountAsync(userId, cancellationToken).ConfigureAwait(false);
        }

        await deskUsers.JoinInboxAsync(userId, cancellationToken).ConfigureAwait(false);
        await alerts.TryTurnOnAsync(userId, cancellationToken).ConfigureAwait(false);
    }

    /// <summary>
    /// Makes the Desk user, or adopts the one that already has the Person's email, and stores it, unfinished, at once.
    /// The Person proved the email when they signed in, so the Desk user with that email is theirs. When another
    /// Person already holds that Desk user, a Linked user the Person got meanwhile is resumed; with none, it fails.
    /// </summary>
    private async Task<LinkedUser> CreateDeskUserAsync(string personId, CancellationToken cancellationToken)
    {
        var person = await PersonAsync(personId, cancellationToken).ConfigureAwait(false);

        var userId = await deskUsers.CreateUserAsync(person.Name, person.Email, cancellationToken).ConfigureAwait(false);

        var link = new LinkedUser(personId, HubApps.Desk, userId.ToString(CultureInfo.InvariantCulture), Ready: false);

        if (await links.SaveAsync(link, cancellationToken).ConfigureAwait(false) == LinkResult.Saved)
        {
            return link;
        }

        return await links.GetAsync(personId, HubApps.Desk, cancellationToken).ConfigureAwait(false)
            ?? throw Taken(link);
    }

    /// <summary>Linked app make: one step, so there is no half-done state to resume.</summary>
    private async Task<LinkState> LinkedAppAsync(string personId, ILinkedApp app, CancellationToken cancellationToken)
    {
        if (await links.GetAsync(personId, app.App, cancellationToken).ConfigureAwait(false) is { Ready: true })
        {
            return LinkState.Ready;
        }

        var person = await PersonAsync(personId, cancellationToken).ConfigureAwait(false);
        var userId = await app.CreateUserAsync(person.Name, person.Email, cancellationToken).ConfigureAwait(false);

        await SaveAsync(new LinkedUser(personId, app.App, userId, Ready: true), cancellationToken).ConfigureAwait(false);

        return LinkState.Ready;
    }

    /// <summary>
    /// Whether the Person has a Linked user to the same outside user in another app of <paramref name="app"/>'s user
    /// group.
    /// </summary>
    private async Task<bool> SharesUserAsync(LinkedUser link, ILinkedApp app, CancellationToken cancellationToken)
    {
        if (app.UserGroup is not { } group)
        {
            return false;
        }

        var others = linkedApps
            .Where(other => other.App != app.App && other.UserGroup == group)
            .Select(other => other.App)
            .ToHashSet(StringComparer.Ordinal);

        if (others.Count == 0)
        {
            return false;
        }

        var personLinks = await links.ListAsync(link.PersonId, cancellationToken).ConfigureAwait(false);

        return personLinks.Any(other => others.Contains(other.App) && other.ExternalId == link.ExternalId);
    }

    private ILinkedApp LinkedApp(string app)
        => linkedApps.FirstOrDefault(linked => linked.App == app)
            ?? throw new ArgumentOutOfRangeException(nameof(app), app, "no Linked app has this id.");

    private async Task SaveAsync(LinkedUser link, CancellationToken cancellationToken)
    {
        if (await links.SaveAsync(link, cancellationToken).ConfigureAwait(false) == LinkResult.TakenByAnotherPerson)
        {
            throw Taken(link);
        }
    }

    private async Task<PersonCard> PersonAsync(string personId, CancellationToken cancellationToken)
        => await people.FindAsync(personId, cancellationToken).ConfigureAwait(false)
            ?? throw new KeyNotFoundException($"no Person has id {personId}.");

    private static InvalidOperationException Taken(LinkedUser link)
        => new($"The {link.App} user {link.ExternalId} is another Person's Linked user.");
}
