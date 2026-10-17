using AgentCore.Application.Blobs;
using AgentCore.Application.Ports;

namespace HubCore.TestKit.Fakes;

/// <summary>An <see cref="IBlobStore"/> in a dictionary, with a recognisable fake link.</summary>
public sealed class InMemoryBlobStore : IBlobStore
{
    private readonly Dictionary<(string Owner, string Name), (string MediaType, byte[] Bytes)> _blobs = [];

    /// <summary>Gets every blob stored, keyed by owner and name.</summary>
    public IReadOnlyDictionary<(string Owner, string Name), (string MediaType, byte[] Bytes)> Blobs => _blobs;

    /// <inheritdoc />
    public async ValueTask<BlobRef> PutAsync(BlobWrite write, CancellationToken cancellationToken = default)
    {
        using MemoryStream copy = new();
        await write.Content.CopyToAsync(copy, cancellationToken);
        _blobs[(write.OwnerId, write.Name)] = (write.MediaType, copy.ToArray());
        return new BlobRef(write.OwnerId, write.Name, write.MediaType, write.Length);
    }

    /// <inheritdoc />
    public ValueTask<BlobRead?> OpenReadAsync(string ownerId, string name, CancellationToken cancellationToken = default)
        => ValueTask.FromResult(_blobs.TryGetValue((ownerId, name), out var blob)
            ? new BlobRead(blob.MediaType, blob.Bytes.Length, new MemoryStream(blob.Bytes))
            : null);

    /// <inheritdoc />
    public ValueTask<BlobRef?> StatAsync(string ownerId, string name, CancellationToken cancellationToken = default)
        => ValueTask.FromResult(_blobs.TryGetValue((ownerId, name), out var blob)
            ? new BlobRef(ownerId, name, blob.MediaType, blob.Bytes.Length)
            : null);

    /// <inheritdoc />
    public ValueTask<Uri?> LinkAsync(BlobRef blob, TimeSpan lifetime, CancellationToken cancellationToken = default)
        => ValueTask.FromResult<Uri?>(new Uri($"https://blobs.test/{blob.OwnerId}/{blob.Name}?ttl={(int)lifetime.TotalSeconds}"));

    /// <inheritdoc />
    public ValueTask DeleteByOwnerAsync(string ownerId, CancellationToken cancellationToken = default)
    {
        foreach (var key in _blobs.Keys.Where(key => key.Owner == ownerId).ToList())
        {
            _blobs.Remove(key);
        }

        return ValueTask.CompletedTask;
    }
}
