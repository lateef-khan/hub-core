using System.Globalization;

using HubCore.Desk;

namespace HubCore.Launcher;

/// <summary>
/// Makes a Person a Desk user or a CRM user and records the Linked user: the calls behind "give this Person the Desk"
/// and "give this Person the CRM" in the Implementation's settings.
/// </summary>
public sealed class LinkPerson
{
    private readonly ILinkedUserStore links;
    private readonly IPersonDirectory people;
    private readonly DeskUsers deskUsers;
    private readonly CrmUsers? crmUsers;

    internal LinkPerson(ILinkedUserStore links, IPersonDirectory people, DeskUsers deskUsers, CrmUsers? crmUsers)
    {
        this.links = links;
        this.people = people;
        this.deskUsers = deskUsers;
        this.crmUsers = crmUsers;
    }

    /// <summary>
    /// Makes <paramref name="app"/>'s user for a Person and records the Linked user, or finishes a make that an earlier
    /// attempt left half done. A user the app already has under the Person's email is adopted.
    /// </summary>
    /// <param name="personId">The Person's id.</param>
    /// <param name="app"><see cref="HubApps.Desk"/> or <see cref="HubApps.Crm"/>.</param>
    /// <param name="cancellationToken">Cancels the wait.</param>
    /// <returns><see cref="LinkState.Ready"/>, since this only returns once the Linked user is ready.</returns>
    /// <exception cref="KeyNotFoundException">No Person has <paramref name="personId"/>.</exception>
    /// <exception cref="ArgumentOutOfRangeException"><paramref name="app"/> is neither app.</exception>
    /// <exception cref="InvalidOperationException">
    /// The app's user is another Person's Linked user, or <paramref name="app"/> is the CRM and the CRM sign-in add-on
    /// is off.
    /// </exception>
    /// <exception cref="HttpRequestException">
    /// The Desk or the CRM refused a call: a <c>ChatwootApiException</c> or a <c>TwentyApiException</c>, each with the
    /// status and what the app said.
    /// </exception>
    public Task<LinkState> RunAsync(string personId, string app, CancellationToken cancellationToken)
    {
        ArgumentException.ThrowIfNullOrEmpty(personId);

        return app switch
        {
            HubApps.Desk => DeskAsync(personId, cancellationToken),
            HubApps.Crm => CrmAsync(personId, cancellationToken),
            _ => throw new ArgumentOutOfRangeException(nameof(app), app, "unknown Hub app."),
        };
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

    /// <summary>CRM make: one step, so there is no half-done state to resume.</summary>
    private async Task<LinkState> CrmAsync(string personId, CancellationToken cancellationToken)
    {
        var crm = crmUsers ?? throw new InvalidOperationException(
            "CRM users are made through the CRM sign-in add-on. Call builder.AddCrmSignIn().");

        if (await links.GetAsync(personId, HubApps.Crm, cancellationToken).ConfigureAwait(false) is { Ready: true })
        {
            return LinkState.Ready;
        }

        var person = await PersonAsync(personId, cancellationToken).ConfigureAwait(false);
        var userId = await crm.CreateUserAsync(person.Name, person.Email, cancellationToken).ConfigureAwait(false);

        await SaveAsync(new LinkedUser(personId, HubApps.Crm, userId, Ready: true), cancellationToken).ConfigureAwait(false);

        return LinkState.Ready;
    }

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
