/** Where the host starts a sign-in through the ERP. Hub Core maps it with `AddErpSignIn`. */
export const SIGN_IN_PATH = "/signin";

/** Where the host ends the session. Hub Core maps it with `AddErpSignIn`. */
export const SIGN_OUT_PATH = "/signout";

/** The route that says who is signed in. Hub Core maps it with `AddErpAccess`. */
export const ME_PATH = "/v1/me";
