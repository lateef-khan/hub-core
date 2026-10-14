namespace HubCore.ErpNext;

/// <summary>Sign-in links for ERPNext.</summary>
public sealed class SignInClient
{
    private readonly ErpNextConnection connection;
    private readonly TimeProvider clock;

    internal SignInClient(ErpNextConnection connection, TimeProvider clock)
    {
        this.connection = connection;
        this.clock = clock;
    }

    /// <summary>
    /// Builds the address that signs an ERPNext user in: the <c>hub_sign_in.sign_in</c> method with a note that is good
    /// for sixty seconds. It makes no call to ERPNext.
    /// </summary>
    /// <param name="userName">The user's id in ERPNext.</param>
    /// <returns>The sign-in URL, which starts with <see cref="ErpNextOptions.PublicUrl"/>.</returns>
    public string CreateUrl(string userName)
    {
        ArgumentException.ThrowIfNullOrEmpty(userName);

        return $"{connection.SignInPage}?note={Uri.EscapeDataString(HubNote.ForErp(userName, connection.Secret, clock))}";
    }
}
