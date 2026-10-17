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
    public TwentyHubClient(HttpClient httpClient, IOptions<TwentyHubOptions> options)
    {
        ArgumentNullException.ThrowIfNull(httpClient);
        ArgumentNullException.ThrowIfNull(options);

        var connection = new TwentyConnection(httpClient, options.Value);

        Users = new UsersClient(connection);
    }

    /// <summary>CRM users.</summary>
    public UsersClient Users { get; }
}
