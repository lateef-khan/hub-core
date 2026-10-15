namespace HubCore.Twenty.SignIn;

/// <summary>Sign-in links for the CRM.</summary>
public sealed class SignInClient
{
    private readonly TwentyConnection connection;
    private readonly TimeProvider clock;

    internal SignInClient(TwentyConnection connection, TimeProvider clock)
    {
        this.connection = connection;
        this.clock = clock;
    }

    /// <summary>
    /// Builds the address that signs a CRM user in: the CRM's sign-in page with a note that is good
    /// for sixty seconds. It makes no call to the CRM.
    /// </summary>
    /// <param name="userId">The user's id in the CRM.</param>
    /// <returns>The sign-in URL, which starts with <see cref="TwentyHubOptions.PublicUrl"/>.</returns>
    public string CreateUrl(string userId)
    {
        ArgumentException.ThrowIfNullOrEmpty(userId);

        return $"{connection.SignInPage}?note={Uri.EscapeDataString(HubNote.ForCrm(userId, connection.Secret, clock))}";
    }
}
