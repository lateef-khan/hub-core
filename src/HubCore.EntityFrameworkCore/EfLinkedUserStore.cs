using Microsoft.EntityFrameworkCore;

namespace HubCore.EntityFrameworkCore;

/// <summary>
/// Hub Core's Linked users in the Implementation's own database, through the table that
/// <see cref="LinkedUserModelBuilderExtensions.ApplyHubCoreLinkedUsers"/> maps into its <typeparamref name="TContext"/>.
/// A Person's id must be a GUID; any other id has no Linked user. A save over a row that was read and then removed
/// fails with <see cref="DbUpdateConcurrencyException"/> rather than putting the row back.
/// </summary>
/// <typeparam name="TContext">The Implementation's context.</typeparam>
/// <param name="db">The Implementation's context, in the scope of this store.</param>
public sealed class EfLinkedUserStore<TContext>(TContext db) : ILinkedUserStore
    where TContext : DbContext
{
    private DbSet<LinkedUserRow> Rows => db.Set<LinkedUserRow>();

    /// <inheritdoc />
    public async Task<LinkedUser?> GetAsync(string personId, string app, CancellationToken cancellationToken)
        => Guid.TryParse(personId, out var id)
            ? ToPort(Track(await Rows.AsNoTracking().SingleOrDefaultAsync(l => l.UserId == id && l.App == app, cancellationToken).ConfigureAwait(false)))
            : null;

    /// <inheritdoc />
    public async Task<IReadOnlyList<LinkedUser>> ListAsync(string personId, CancellationToken cancellationToken)
    {
        if (!Guid.TryParse(personId, out var id))
        {
            return [];
        }

        var rows = await Rows.AsNoTracking().Where(l => l.UserId == id).ToListAsync(cancellationToken).ConfigureAwait(false);

        return [.. rows.Select(row => ToPort(Track(row))!)];
    }

    /// <inheritdoc />
    public async Task<LinkedUser?> FindByExternalIdAsync(string app, string externalId, CancellationToken cancellationToken)
        => ToPort(Track(await Rows
            .AsNoTracking()
            .SingleOrDefaultAsync(l => l.App == app && l.ExternalId == externalId, cancellationToken)
            .ConfigureAwait(false)));

    /// <inheritdoc />
    /// <exception cref="DbUpdateConcurrencyException">The row was read in this scope and removed before the save.</exception>
    public async Task<LinkResult> SaveAsync(LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(linkedUser);

        var personId = Guid.Parse(linkedUser.PersonId);

        try
        {
            await WriteAsync(personId, linkedUser, cancellationToken).ConfigureAwait(false);
        }
        catch (DbUpdateException ex) when (ex is not DbUpdateConcurrencyException)
        {
            // Any provider reports a clash on the unique index as a DbUpdateException. Whether it was that clash,
            // and whose it was, is read back instead of parsed from the provider's error.
            Forget(ex);

            if (await FindByExternalIdAsync(linkedUser.App, linkedUser.ExternalId, cancellationToken).ConfigureAwait(false) is { } holder
                && Guid.Parse(holder.PersonId) != personId)
            {
                return LinkResult.TakenByAnotherPerson;
            }

            // Another request saved this Person's link first; this save goes over it. A failure that was not a clash
            // fails again here and reaches the caller.
            await WriteAsync(personId, linkedUser, cancellationToken).ConfigureAwait(false);
        }

        return LinkResult.Saved;
    }

    /// <inheritdoc />
    public async Task DeleteAsync(string personId, string app, CancellationToken cancellationToken)
    {
        if (Guid.TryParse(personId, out var id))
        {
            await Rows.Where(l => l.UserId == id && l.App == app).ExecuteDeleteAsync(cancellationToken).ConfigureAwait(false);
        }
    }

    private async Task WriteAsync(Guid personId, LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        var row = await Rows.FindAsync([personId, linkedUser.App], cancellationToken).ConfigureAwait(false);

        if (row is null)
        {
            Rows.Add(new LinkedUserRow { UserId = personId, App = linkedUser.App, ExternalId = linkedUser.ExternalId, Ready = linkedUser.Ready });
        }
        else
        {
            row.ExternalId = linkedUser.ExternalId;
            row.Ready = linkedUser.Ready;
        }

        await db.SaveChangesAsync(cancellationToken).ConfigureAwait(false);
    }

    private LinkedUserRow? Track(LinkedUserRow? read)
    {
        if (read is null)
        {
            return null;
        }

        if (db.ChangeTracker.Entries<LinkedUserRow>().FirstOrDefault(e => e.Entity.UserId == read.UserId && e.Entity.App == read.App) is not { } entry)
        {
            Rows.Attach(read);
            return read;
        }

        entry.OriginalValues.SetValues(read);
        entry.CurrentValues.SetValues(read);
        entry.State = EntityState.Unchanged;
        return entry.Entity;
    }

    private static void Forget(DbUpdateException failed)
    {
        foreach (var entry in failed.Entries)
        {
            entry.State = EntityState.Detached;
        }
    }

    private static LinkedUser? ToPort(LinkedUserRow? row)
        => row is null ? null : new LinkedUser(row.UserId.ToString(), row.App, row.ExternalId, row.Ready);
}
