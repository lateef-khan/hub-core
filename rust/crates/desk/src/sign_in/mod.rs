//! The two doors a signed-out member of staff goes through. `GET /desk/open` sends them to
//! ERPNext to sign in. `GET /desk/callback` is where ERPNext sends them back: the program links
//! them to a Chatwoot user and sends them on to Chatwoot with a one-time sign-in link.

mod handlers;
mod oauth_http;
mod userinfo;
mod utils;

use secrecy::ExposeSecret;
use std::sync::Arc;
use std::time::Duration;

use axum::Router;
use axum::routing::get;
use oauth2::basic::BasicClient;
use oauth2::{
    AuthType, AuthUrl, ClientId, ClientSecret, EndpointNotSet, EndpointSet, RedirectUrl, TokenUrl,
};
use url::Url;

use crate::link::LinkPerson;
use crate::members::Members;
use crate::open_guard::OpenGuard;
use crate::settings::{Roles, Settings};
pub use userinfo::Userinfo;

const AUTHORIZE: [&str; 3] = ["api", "method", "frappe.integrations.oauth2.authorize"];
const TOKEN: [&str; 3] = ["api", "method", "frappe.integrations.oauth2.get_token"];
const USERINFO: [&str; 3] = ["api", "method", "frappe.integrations.oauth2.openid_profile"];

type OAuthClient =
    BasicClient<EndpointSet, EndpointNotSet, EndpointNotSet, EndpointNotSet, EndpointSet>;

#[derive(Debug)]
pub struct SignIn {
    oauth: OAuthClient,
    http: reqwest::Client,
    userinfo_url: Url,
    roles: Roles,
    secure_cookie: bool,
    link: LinkPerson,
    members: Members,
    guard: OpenGuard,
}

impl SignIn {
    /// # Panics
    ///
    /// When `settings` hold a URL that cannot take a path, or the TLS backend cannot start.
    pub fn new(
        settings: &Settings,
        link: LinkPerson,
        members: Members,
        guard: OpenGuard,
    ) -> Arc<Self> {
        let redirect = settings
            .public_url
            .join("/desk/callback")
            .expect("a public URL can take a path");
        // ERPNext reads a Basic header as an API key, so the secret goes in the body.
        let oauth = BasicClient::new(ClientId::new(settings.client_id.clone()))
            .set_client_secret(ClientSecret::new(
                settings.client_secret.expose_secret().to_owned(),
            ))
            .set_auth_uri(AuthUrl::from_url(erp_url(
                settings
                    .erp_public_url
                    .as_ref()
                    .unwrap_or(&settings.erp_url),
                AUTHORIZE,
            )))
            .set_token_uri(TokenUrl::from_url(erp_url(&settings.erp_url, TOKEN)))
            .set_redirect_uri(RedirectUrl::from_url(redirect))
            .set_auth_type(AuthType::RequestBody);

        Arc::new(Self {
            oauth,
            http: reqwest::Client::builder()
                .timeout(Duration::from_secs(30))
                .redirect(reqwest::redirect::Policy::none())
                .build()
                .expect("the HTTP client starts"),
            userinfo_url: erp_url(&settings.erp_url, USERINFO),
            roles: settings.roles.clone(),
            secure_cookie: settings.public_url.scheme() == "https",
            link,
            members,
            guard,
        })
    }

    /// `GET /desk/open` and `GET /desk/callback`.
    pub fn router(self: Arc<Self>) -> Router {
        Router::new()
            .route("/desk/open", get(handlers::open))
            .route("/desk/callback", get(handlers::callback))
            .with_state(self)
    }
}

fn erp_url(base: &Url, segments: [&str; 3]) -> Url {
    let mut url = base.clone();
    url.path_segments_mut()
        .expect("an ERPNext URL can hold a path")
        .pop_if_empty()
        .extend(segments);
    url
}
