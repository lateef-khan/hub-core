namespace HubCore.TestKit.Fakes;

/// <summary>A Phone System that records transfers and answers fixed extensions and line owners.</summary>
/// <param name="takes">What every transfer answers.</param>
/// <param name="extensions">What every extension list answers.</param>
/// <param name="throws">When set, every transfer fails with it.</param>
public sealed class FakePhoneSystem(bool takes = true, IReadOnlySet<string>? extensions = null, Exception? throws = null) : IPhoneSystem
{
    /// <summary>The targets of every transfer asked for, in order.</summary>
    public List<Uri> Transfers { get; } = [];

    /// <summary>What every transfer was handed, in order.</summary>
    public List<PhoneTransfer> Handed { get; } = [];

    /// <summary>How many times the extensions were listed.</summary>
    public int ExtensionReads { get; private set; }

    /// <summary>Each line's owner email, by line id. A line not in it has no owner.</summary>
    public Dictionary<string, string> LineOwners { get; } = [];

    /// <inheritdoc />
    public Task<bool> TransferAsync(Uri target, PhoneTransfer transfer, CancellationToken cancellationToken)
    {
        Transfers.Add(target);
        Handed.Add(transfer);
        return throws is null ? Task.FromResult(takes) : Task.FromException<bool>(throws);
    }

    /// <inheritdoc />
    public Task<IReadOnlySet<string>?> ListExtensionsAsync(CancellationToken cancellationToken)
    {
        ExtensionReads++;
        return Task.FromResult(extensions);
    }

    /// <inheritdoc />
    public Task<string?> FindLineOwnerEmailAsync(string lineId, CancellationToken cancellationToken)
        => Task.FromResult(LineOwners.TryGetValue(lineId, out var email) ? email : null);
}
