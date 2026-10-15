using HubCore.Launcher;

namespace HubCore.Tests.Launcher;

/// <summary>A Linked app that answers from memory and records what it was asked.</summary>
internal sealed class FakeLinkedApp(string app, string name, string? tileUrl = null) : ILinkedApp
{
    private readonly List<string> calls = [];
    private readonly Lock gate = new();

    public string App { get; } = app;

    public string Name { get; } = name;

    public string TileUrl { get; } = tileUrl ?? $"https://{app}.example.test/app";

    public string? UserGroup { get; init; }

    /// <summary>The id <see cref="CreateUserAsync"/> returns.</summary>
    public string NewUserId { get; init; } = $"{app}-user";

    /// <summary>When set, <see cref="RemoveUserAsync"/> throws it.</summary>
    public HttpRequestException? RemoveFails { get; init; }

    /// <summary>Every call, as <c>sign-in:id</c>, <c>create:name:email</c> or <c>remove:id</c>.</summary>
    public IReadOnlyList<string> Calls
    {
        get
        {
            lock (gate)
            {
                return [.. calls];
            }
        }
    }

    public Task<Uri?> SignInUrlAsync(LinkedUser linkedUser, CancellationToken cancellationToken)
    {
        Record($"sign-in:{linkedUser.ExternalId}");
        return Task.FromResult<Uri?>(new Uri($"https://{App}.example.test/sign-in?user={linkedUser.ExternalId}"));
    }

    public Task<string> CreateUserAsync(string name, string email, CancellationToken cancellationToken)
    {
        Record($"create:{name}:{email}");
        return Task.FromResult(NewUserId);
    }

    public Task RemoveUserAsync(string externalId, CancellationToken cancellationToken)
    {
        Record($"remove:{externalId}");
        return RemoveFails is null ? Task.CompletedTask : Task.FromException(RemoveFails);
    }

    private void Record(string call)
    {
        lock (gate)
        {
            calls.Add(call);
        }
    }
}
