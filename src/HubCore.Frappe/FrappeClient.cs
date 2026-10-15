using Microsoft.Extensions.Options;

namespace HubCore.Frappe;

/// <summary>
/// The client for Frappe. Every call Frappe refuses throws <see cref="FrappeApiException"/>.
/// </summary>
public sealed class FrappeClient
{
    /// <summary>Creates the client. <c>AddFrappeClient</c> registers it with a typed <see cref="HttpClient"/>.</summary>
    /// <param name="httpClient">The HTTP client every call goes through.</param>
    /// <param name="options">Where the Frappe site is, the API key and the secret.</param>
    /// <param name="timeProvider">The clock a sign-in note's expiry is read from. Defaults to the system clock.</param>
    public FrappeClient(HttpClient httpClient, IOptions<FrappeOptions> options, TimeProvider? timeProvider = null)
    {
        ArgumentNullException.ThrowIfNull(httpClient);
        ArgumentNullException.ThrowIfNull(options);

        var connection = new FrappeConnection(httpClient, options.Value);

        Users = new UsersClient(connection);
        SignIn = new SignInClient(connection, timeProvider ?? TimeProvider.System);
    }

    /// <summary>Frappe users.</summary>
    public UsersClient Users { get; }

    /// <summary>Sign-in links.</summary>
    public SignInClient SignIn { get; }
}
