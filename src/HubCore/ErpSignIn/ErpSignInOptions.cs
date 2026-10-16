namespace HubCore.ErpSignIn;

/// <summary>
/// The ERP as the Implementation's sign-in: a Frappe site's OAuth server signs Persons in, and its users and roles say
/// who they are and what they hold.
/// </summary>
public sealed class ErpSignInOptions
{
    /// <summary>The configuration section these are bound from.</summary>
    public const string SectionName = "Auth:Erp";

    /// <summary>The shortest <see cref="ClientSecret"/> accepted. Frappe signs the ID token HS256 with it, and .NET refuses a shorter key.</summary>
    public const int MinimumClientSecretLength = 32;

    /// <summary>The ERP's public origin, which is also its OAuth issuer, such as <c>https://erp.example.com</c>.</summary>
    public string Authority { get; set; } = string.Empty;

    /// <summary>The Hub's OAuth Client in the ERP.</summary>
    public string ClientId { get; set; } = string.Empty;

    /// <summary>
    /// The client's secret. Frappe signs the ID token with it, so it must be at least <see cref="MinimumClientSecretLength"/>
    /// characters. Frappe does not check it when it trades a code for tokens: PKCE, which Hub Core always uses, is the lock.
    /// </summary>
    public string ClientSecret { get; set; } = string.Empty;

    /// <summary>Where users are read from the ERP's REST API, as the server reaches it. Empty means <see cref="Authority"/>.</summary>
    public string ApiUrl { get; set; } = string.Empty;

    /// <summary>The API key of the ERP user users are read as. It needs read on <c>User</c>, at permission levels 0 and 1 (level 1 holds the roles).</summary>
    public string ApiKey { get; set; } = string.Empty;

    /// <summary>The API secret that goes with <see cref="ApiKey"/>.</summary>
    public string ApiSecret { get; set; } = string.Empty;

    /// <summary>How long the session cookie lasts with no visit. The cookie slides, so each visit renews it. The ERP signs the Person in again after it.</summary>
    public TimeSpan SessionLifetime { get; set; } = TimeSpan.FromHours(1);

    /// <summary>The session cookie's name. A name starting <c>__Host-</c> needs <see cref="SecurePolicy"/> <see cref="CookieSecurePolicy.Always"/>.</summary>
    public string CookieName { get; set; } = "hub_session";

    /// <summary>
    /// Whether the session cookie needs HTTPS. The default follows the request, so a local lab on <c>http</c> works; set
    /// <see cref="CookieSecurePolicy.Always"/> in production.
    /// </summary>
    public CookieSecurePolicy SecurePolicy { get; set; } = CookieSecurePolicy.SameAsRequest;

    /// <summary>Where a Person lands after signing in when the visit named no place of its own.</summary>
    public string DefaultReturnPath { get; set; } = "/";

    /// <summary>Where on the ERP a Person lands after signing out, appended to <see cref="Authority"/>.</summary>
    public string SignOutReturnPath { get; set; } = "/desk";

    /// <summary>The paths that need a signed-in Person. Hub Core's routes are under <c>/v1</c>; add the host's own, such as AgentCore's.</summary>
    public string[] ProtectedPathPrefixes { get; set; } = ["/v1"];

    /// <summary>
    /// Paths a protected prefix covers that stay open anyway, checked first: the public chat, and any route that checks
    /// its caller itself, such as the phone call route. An endpoint marked <c>AllowAnonymous</c> is open too.
    /// </summary>
    public string[] OpenPathPrefixes { get; set; } = ["/v1/public"];

    /// <summary>Paths a banned Person may still call, such as the route that tells the web app they are banned.</summary>
    public string[] BannedMayCall { get; set; } = [];
}
