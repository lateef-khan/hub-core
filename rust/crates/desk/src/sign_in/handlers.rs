use std::sync::Arc;

use axum::extract::{Query, State};
use axum::http::header::{CACHE_CONTROL, CONTENT_TYPE, COOKIE, LOCATION, RETRY_AFTER, SET_COOKIE};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use oauth2::{AuthorizationCode, CsrfToken, Scope, TokenResponse};
use serde::Deserialize;

use super::SignIn;
use super::oauth_http::OAuthHttp;
use super::userinfo::Userinfo;
use super::utils::{cookie, pages};
use crate::link::Person;
use crate::open_guard::OpenGuard;

/// ERPNext's one scope that gives the profile the program reads. `openid` would make it sign an
/// ID token that has no key to check it with.
const SCOPE: &str = "all";

#[derive(Debug, Deserialize)]
pub(super) struct CallbackQuery {
    code: Option<String>,
    state: Option<String>,
}

/// Sends the browser to ERPNext's sign-in, with a fresh `state` kept in a cookie.
pub(super) async fn open(State(sign_in): State<Arc<SignIn>>) -> Response {
    let (url, state) = sign_in
        .oauth
        .authorize_url(CsrfToken::new_random)
        .add_scope(Scope::new(SCOPE.to_owned()))
        .url();
    (
        StatusCode::FOUND,
        [
            (LOCATION, url.to_string()),
            (
                SET_COOKIE,
                cookie::set(state.secret(), sign_in.secure_cookie),
            ),
            (CACHE_CONTROL, "no-store".to_owned()),
        ],
    )
        .into_response()
}

/// ERPNext sends the browser back with a `code`: trade it for the person's profile, link them
/// to a Chatwoot user, and send them to Chatwoot signed in.
pub(super) async fn callback(
    State(sign_in): State<Arc<SignIn>>,
    Query(query): Query<CallbackQuery>,
    headers: HeaderMap,
) -> Response {
    let remembered = headers
        .get(COOKIE)
        .and_then(|header| header.to_str().ok())
        .and_then(|header| cookie::read(header, cookie::STATE_COOKIE));
    let (Some(code), Some(state)) = (query.code, query.state) else {
        return refuse(
            &sign_in,
            StatusCode::BAD_REQUEST,
            "The sign-in did not finish. Open the Desk again.",
        );
    };
    if remembered != Some(state.as_str()) {
        return refuse(
            &sign_in,
            StatusCode::BAD_REQUEST,
            "The sign-in did not finish. Open the Desk again.",
        );
    }

    let person = match sign_in.person(code).await {
        Ok(Ok(person)) => person,
        Ok(Err(refusal)) => return refuse(&sign_in, StatusCode::FORBIDDEN, refusal),
        Err(error) => {
            tracing::warn!(%error, "could not read the person from ERPNext");
            return refuse(
                &sign_in,
                StatusCode::BAD_GATEWAY,
                "ERPNext did not answer. Try again in a minute.",
            );
        }
    };

    if !sign_in.guard.try_open(&person.email) {
        let mut response = refuse(
            &sign_in,
            StatusCode::TOO_MANY_REQUESTS,
            "Could not sign in to the Desk. Reload in a minute.",
        );
        response.headers_mut().insert(
            RETRY_AFTER,
            OpenGuard::WINDOW
                .as_secs()
                .to_string()
                .parse()
                .expect("a number is header text"),
        );
        return response;
    }

    let link = async {
        let user_id = sign_in.link.run(&person).await?;
        sign_in.members.sign_in_link(user_id).await
    }
    .await;
    match link {
        Ok(url) => (
            StatusCode::FOUND,
            [
                (LOCATION, url.to_string()),
                (SET_COOKIE, cookie::clear(sign_in.secure_cookie)),
                (CACHE_CONTROL, "no-store".to_owned()),
            ],
        )
            .into_response(),
        Err(error) => {
            // Chatwoot only hands out the link on success, so an error never holds it.
            tracing::warn!(%error, "could not link a person to Chatwoot");
            refuse(
                &sign_in,
                StatusCode::BAD_GATEWAY,
                "Chatwoot did not answer. Try again in a minute.",
            )
        }
    }
}

impl SignIn {
    /// The person behind a `code`. The inner error is the line to show a person who may not
    /// come in.
    async fn person(&self, code: String) -> Result<Result<Person, &'static str>, SignInError> {
        let token = self
            .oauth
            .exchange_code(AuthorizationCode::new(code))
            .request_async(&OAuthHttp(self.http.clone()))
            .await
            .map_err(|error| SignInError::Token(error.to_string()))?;
        let info = Userinfo::fetch(
            &self.http,
            self.userinfo_url.clone(),
            token.access_token().secret(),
        )
        .await
        .map_err(SignInError::Userinfo)?;

        if !info.roles.contains(&self.role) {
            return Ok(Err("Your account may not use the Desk."));
        }
        let Some(email) = info.email.filter(|email| !email.is_empty()) else {
            return Ok(Err("ERPNext gave no email for your account."));
        };
        Ok(Ok(Person {
            name: info
                .name
                .filter(|name| !name.is_empty())
                .unwrap_or_else(|| email.clone()),
            email,
        }))
    }
}

#[derive(Debug, thiserror::Error)]
enum SignInError {
    #[error("ERPNext refused the code: {0}")]
    Token(String),
    #[error("ERPNext gave no profile: {0}")]
    Userinfo(reqwest::Error),
}

/// A plain page that ends the sign-in. The `state` cookie is spent either way.
fn refuse(sign_in: &SignIn, status: StatusCode, text: &str) -> Response {
    (
        status,
        [
            (CONTENT_TYPE, "text/html; charset=utf-8".to_owned()),
            (CACHE_CONTROL, "no-store".to_owned()),
            (SET_COOKIE, cookie::clear(sign_in.secure_cookie)),
        ],
        pages::plain("Could not sign in", text),
    )
        .into_response()
}
