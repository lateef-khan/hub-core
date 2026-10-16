namespace HubCore.ErpSignIn;

/// <summary>A Person's name and email, read from their ERP user. Register it with <c>UsePersonDirectory</c>.</summary>
/// <param name="users">The ERP's users.</param>
public sealed class ErpPersonDirectory(ErpUsers users) : IPersonDirectory
{
    /// <inheritdoc />
    public async Task<PersonCard?> FindAsync(string personId, CancellationToken cancellationToken)
        => Guid.TryParse(personId, out var id) && await users.FindByPersonIdAsync(id, cancellationToken).ConfigureAwait(false) is { } user
            ? Card(user)
            : null;

    /// <inheritdoc />
    public async Task<PersonCard?> FindByEmailAsync(string email, CancellationToken cancellationToken)
        => await users.GetAsync(email, cancellationToken).ConfigureAwait(false) is { } user ? Card(user) : null;

    private static PersonCard Card(ErpUser user) => new(user.PersonId.ToString(), user.FullName, user.Email);
}
