/** Where the host starts a sign-in through the ERP. The host maps it (v0.16.0 Hub Core did it with `AddErpSignIn`). */
export const SIGN_IN_PATH = "/signin";

/** Where the host ends the session. The host maps it (v0.16.0 Hub Core did it with `AddErpSignIn`). */
export const SIGN_OUT_PATH = "/signout";

/** The route that says who is signed in. The host maps it (v0.16.0 Hub Core did it with `AddErpAccess`). */
export const ME_PATH = "/v1/me";
