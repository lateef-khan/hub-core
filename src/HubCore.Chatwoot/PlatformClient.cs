namespace HubCore.Chatwoot;

/// <summary>
/// Chatwoot's Platform API, sent with <see cref="ChatwootOptions.PlatformToken"/>. Each call throws
/// <see cref="InvalidOperationException"/> when that token is not set.
/// </summary>
public sealed class PlatformClient
{
    internal PlatformClient(ChatwootConnection connection)
    {
        Users = new PlatformUsersClient(connection);
        AccountUsers = new PlatformAccountUsersClient(connection);
    }

    /// <summary>Users.</summary>
    public PlatformUsersClient Users { get; }

    /// <summary>Users' membership of the account in <see cref="ChatwootOptions.AccountId"/>.</summary>
    public PlatformAccountUsersClient AccountUsers { get; }
}
