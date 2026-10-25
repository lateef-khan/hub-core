use reqwest::Method;
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};

use crate::models::User;
use crate::{Error, OpenWebUiClient};

const ROLE: &str = "user";
const DEFAULT_IMAGE: &str = "/user.png";

#[derive(Deserialize)]
struct UserList {
    users: Vec<User>,
}

/// The body that adds a user.
#[derive(Serialize)]
struct NewUser<'a> {
    name: &'a str,
    email: &'a str,
    password: &'a str,
    role: &'a str,
    profile_image_url: &'a str,
}

/// The body that updates a user. No password keeps the one it has.
#[derive(Serialize)]
struct UserUpdate<'a> {
    name: &'a str,
    email: &'a str,
    role: &'a str,
    profile_image_url: &'a str,
    password: Option<&'a str>,
}

/// Users.
#[derive(Debug, Clone, Copy)]
pub struct Users<'a> {
    client: &'a OpenWebUiClient,
}

impl<'a> Users<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    pub async fn find_by_email(&self, email: &str) -> Result<Option<User>, Error> {
        let mut url = self.client.url(&["api", "v1", "users", ""]);
        url.query_pairs_mut().append_pair("query", email);
        let list: UserList = self.client.get(url).await.map_err(|error| match error {
            Error::Json(error) => {
                Error::Unexpected(format!("the user list is not `{{users: [...]}}`: {error}"))
            }
            other => other,
        })?;
        // The query matches parts of names too; only the exact address is the account.
        Ok(list
            .users
            .into_iter()
            .find(|user| user.email.eq_ignore_ascii_case(email)))
    }

    /// The account a program signs in as: a plain `user` named `name`, with an address of its
    /// own and a password nobody knows. Made when missing; safe to run again. Use
    /// [`Auths::api_key`](crate::Auths::api_key) to get it a key.
    pub async fn upsert_service_account(&self, name: &str) -> Result<User, Error> {
        let email = format!("{}@service.local", name.to_lowercase().replace(' ', "-"));
        if let Some(existing) = self.find_by_email(&email).await? {
            if existing.name == name && existing.role == ROLE {
                return Ok(existing);
            }
            return self.update(&existing, name, ROLE, None).await;
        }
        let url = self.client.url(&["api", "v1", "auths", "add"]);
        let password = random_password();
        let body = NewUser {
            name,
            email: &email,
            password: password.expose_secret(),
            role: ROLE,
            profile_image_url: DEFAULT_IMAGE,
        };
        self.client.send(Method::POST, url, &body).await
    }

    /// Sets the user's name and role, and its password when given.
    pub(crate) async fn update(
        &self,
        user: &User,
        name: &str,
        role: &str,
        password: Option<&SecretString>,
    ) -> Result<User, Error> {
        let url = self.client.url(&["api", "v1", "users", &user.id, "update"]);
        let body = UserUpdate {
            name,
            email: &user.email,
            role,
            profile_image_url: user.profile_image_url.as_deref().unwrap_or(DEFAULT_IMAGE),
            password: password.map(ExposeSecret::expose_secret),
        };
        self.client.send(Method::POST, url, &body).await
    }
}

pub(crate) fn random_password() -> SecretString {
    SecretString::from(format!(
        "{}{}",
        uuid::Uuid::new_v4().simple(),
        uuid::Uuid::new_v4().simple()
    ))
}
