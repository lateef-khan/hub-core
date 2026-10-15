namespace HubCore.TestKit.Fakes;

/// <summary>
/// A Linked user store in memory, with the store's two rules: one Linked user per Person and app, and
/// one Person per app user id.
/// </summary>
public sealed class InMemoryLinkedUserStore : ILinkedUserStore
{
    private readonly List<LinkedUser> _links = [];
    private readonly Lock _gate = new();

    /// <summary>Every Linked user stored now.</summary>
    public IReadOnlyList<LinkedUser> All
    {
        get
        {
            lock (_gate)
            {
                return [.. _links];
            }
        }
    }

    /// <inheritdoc />
    public Task<LinkedUser?> GetAsync(string personId, string app, CancellationToken cancellationToken)
    {
        lock (_gate)
        {
            return Task.FromResult(_links.FirstOrDefault(l => l.PersonId == personId && l.App == app));
        }
    }

    /// <inheritdoc />
    public Task<IReadOnlyList<LinkedUser>> ListAsync(string personId, CancellationToken cancellationToken)
    {
        lock (_gate)
        {
            return Task.FromResult<IReadOnlyList<LinkedUser>>([.. _links.Where(l => l.PersonId == personId)]);
        }
    }

    /// <inheritdoc />
    public Task<LinkedUser?> FindByExternalIdAsync(string app, string externalId, CancellationToken cancellationToken)
    {
        lock (_gate)
        {
            return Task.FromResult(_links.FirstOrDefault(l => l.App == app && l.ExternalId == externalId));
        }
    }

    /// <inheritdoc />
    public Task<LinkResult> SaveAsync(LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        ArgumentNullException.ThrowIfNull(linkedUser);

        lock (_gate)
        {
            if (_links.Any(l => l.App == linkedUser.App && l.ExternalId == linkedUser.ExternalId && l.PersonId != linkedUser.PersonId))
            {
                return Task.FromResult(LinkResult.TakenByAnotherPerson);
            }

            _links.RemoveAll(l => l.PersonId == linkedUser.PersonId && l.App == linkedUser.App);
            _links.Add(linkedUser);
            return Task.FromResult(LinkResult.Saved);
        }
    }

    /// <inheritdoc />
    public Task DeleteAsync(string personId, string app, CancellationToken cancellationToken)
    {
        lock (_gate)
        {
            _links.RemoveAll(l => l.PersonId == personId && l.App == app);
            return Task.CompletedTask;
        }
    }
}
