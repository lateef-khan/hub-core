namespace HubCore.ErpSignIn;

/// <summary>The names the ERP sign-in registers under.</summary>
public static class ErpSignInSchemes
{
    /// <summary>The cookie scheme that holds the Hub's session.</summary>
    public const string Cookie = "HubSession";

    /// <summary>The OpenID Connect scheme that asks the ERP.</summary>
    public const string Erp = "Erp";

    /// <summary>Where the ERP sends the browser back with the code. Register it on the ERP's OAuth Client.</summary>
    public const string CallbackPath = "/signin-erp";

    /// <summary><c>GET /signin?returnUrl=</c> starts a sign-in through the ERP.</summary>
    public const string SignInPath = "/signin";

    /// <summary><c>GET /signout</c> ends the Hub's session.</summary>
    public const string SignOutPath = "/signout";
}
