namespace HubCore.ErpSignIn;

/// <summary>What the ERP says about a Person right now.</summary>
/// <param name="Banned">The ERP user is turned off or gone, so the Person may do nothing.</param>
/// <param name="Roles">The ERP roles the user holds; empty when <paramref name="Banned"/>.</param>
public sealed record ErpAccess(bool Banned, IReadOnlyList<string> Roles);

/// <summary>
/// Reads a Person's access from their ERP user: the ERP's word, with no Permission in it. <c>AddErpAccess</c> maps the
/// <see cref="ErpAccess.Roles"/> onto the company's Permissions (ADR 0011) and caches the answer; a host that does its own
/// mapping caches the answer as long as it can afford to be behind the ERP.
/// </summary>
/// <param name="users">The ERP's users.</param>
public sealed class ErpAccessReader(ErpUsers users)
{
    /// <summary>Reads the access of the Person with this id.</summary>
    /// <param name="personId">The Person id.</param>
    /// <param name="cancellationToken">Cancels the call.</param>
    /// <returns>The access: banned when the user is turned off or missing.</returns>
    public async ValueTask<ErpAccess> ReadAsync(Guid personId, CancellationToken cancellationToken = default)
        => await users.FindByPersonIdAsync(personId, cancellationToken).ConfigureAwait(false) is { Enabled: true } user
            ? new ErpAccess(Banned: false, user.Roles)
            : new ErpAccess(Banned: true, []);
}
