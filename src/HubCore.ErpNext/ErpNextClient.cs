using Microsoft.Extensions.Options;

namespace HubCore.ErpNext;

/// <summary>
/// The client for ERPNext. Every call ERPNext refuses throws <see cref="ErpNextApiException"/>.
/// </summary>
public sealed class ErpNextClient
{
    /// <summary>Creates the client. <c>AddErpNextClient</c> registers it with a typed <see cref="HttpClient"/>.</summary>
    /// <param name="httpClient">The HTTP client every call goes through.</param>
    /// <param name="options">Where ERPNext is, the API key and the secret.</param>
    /// <param name="timeProvider">The clock a sign-in note's expiry is read from. Defaults to the system clock.</param>
    public ErpNextClient(HttpClient httpClient, IOptions<ErpNextOptions> options, TimeProvider? timeProvider = null)
    {
        ArgumentNullException.ThrowIfNull(httpClient);
        ArgumentNullException.ThrowIfNull(options);

        var connection = new ErpNextConnection(httpClient, options.Value);

        Users = new UsersClient(connection);
        SignIn = new SignInClient(connection, timeProvider ?? TimeProvider.System);
    }

    /// <summary>ERPNext users.</summary>
    public UsersClient Users { get; }

    /// <summary>Sign-in links.</summary>
    public SignInClient SignIn { get; }
}
