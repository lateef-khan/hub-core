using Microsoft.Extensions.Options;

namespace HubCore.Twenty.SignIn;

/// <summary>
/// The client for the CRM's sign-in add-on. Every call the CRM refuses throws <see cref="TwentyApiException"/>.
/// </summary>
public sealed class TwentyHubClient
{
    /// <summary>Creates the client. <c>AddTwentyHubClient</c> registers it with a typed <see cref="HttpClient"/>.</summary>
    /// <param name="httpClient">The HTTP client every call goes through.</param>
    /// <param name="options">Where the CRM is and the secret.</param>
    /// <param name="timeProvider">The clock a sign-in note's expiry is read from. Defaults to the system clock.</param>
    public TwentyHubClient(HttpClient httpClient, IOptions<TwentyHubOptions> options, TimeProvider? timeProvider = null)
    {
        ArgumentNullException.ThrowIfNull(httpClient);
        ArgumentNullException.ThrowIfNull(options);

        var connection = new TwentyConnection(httpClient, options.Value);

        Users = new UsersClient(connection);
        SignIn = new SignInClient(connection, timeProvider ?? TimeProvider.System);
    }

    /// <summary>CRM users.</summary>
    public UsersClient Users { get; }

    /// <summary>Sign-in links.</summary>
    public SignInClient SignIn { get; }
}
