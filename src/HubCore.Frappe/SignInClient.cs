namespace HubCore.Frappe;

/// <summary>Sign-in links for Frappe.</summary>
public sealed class SignInClient
{
    private readonly FrappeConnection connection;
    private readonly TimeProvider clock;

    internal SignInClient(FrappeConnection connection, TimeProvider clock)
    {
        this.connection = connection;
        this.clock = clock;
    }

    /// <summary>
    /// Builds the address that signs a Frappe user in: the <c>hub_sign_in.sign_in</c> method with a note that is good
    /// for sixty seconds. It makes no call to Frappe.
    /// </summary>
    /// <param name="userName">The user's id in Frappe.</param>
    /// <param name="app">
    /// The app on the site the link opens, such as <c>erp</c> or <c>crm</c>: the note's <c>aud</c>, which the Frappe app
    /// looks up in its <c>hub_apps</c> site config to choose the landing page.
    /// </param>
    /// <returns>The sign-in URL, which starts with <see cref="FrappeOptions.PublicUrl"/>.</returns>
    public string CreateUrl(string userName, string app)
    {
        ArgumentException.ThrowIfNullOrEmpty(userName);
        ArgumentException.ThrowIfNullOrEmpty(app);

        return $"{connection.SignInPage}?note={Uri.EscapeDataString(HubNote.For(userName, app, connection.Secret, clock))}";
    }
}
