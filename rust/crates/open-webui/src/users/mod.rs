use reqwest::Method;
use secrecy::{ExposeSecret, SecretString};
use serde::{Deserialize, Serialize};

use crate::models::User;
use crate::{Error, OpenWebUiClient};

const ROLE: &str = "user";
/// The address domain of the accounts the programs sign in as. Only these are ever removed.
const SERVICE_DOMAIN: &str = "@service.local";
/// Open WebUI's user list is paged, 30 to a page.
const MAX_PAGES: u32 = 100;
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

    /// The address of the service account called `name`.
    pub fn service_account_email(name: &str) -> String {
        format!("{}{SERVICE_DOMAIN}", name.to_lowercase().replace(' ', "-"))
    }

    /// Every account whose address is on the service domain.
    pub async fn list_service_accounts(&self) -> Result<Vec<User>, Error> {
        let mut found = Vec::new();
        for page in 1..=MAX_PAGES {
            let mut url = self.client.url(&["api", "v1", "users", ""]);
            url.query_pairs_mut()
                .append_pair("query", SERVICE_DOMAIN)
                .append_pair("page", &page.to_string());
            let list: UserList = self.client.get(url).await?;
            if list.users.is_empty() {
                return Ok(found);
            }
            found.extend(
                list.users
                    .into_iter()
                    .filter(|user| user.email.to_lowercase().ends_with(SERVICE_DOMAIN)),
            );
        }
        Err(Error::TooManyPages(MAX_PAGES))
    }

    /// Deletes the user, with their chats and keys.
    pub async fn delete(&self, user: &User) -> Result<(), Error> {
        let url = self.client.url(&["api", "v1", "users", &user.id]);
        self.client.send_unit(Method::DELETE, url, &()).await
    }

    /// The account a program signs in as: a plain `user` named `name`, with an address of its
    /// own and a password nobody knows. Made when missing; safe to run again. Use
    /// [`Auths::api_key`](crate::Auths::api_key) to get it a key.
    pub async fn upsert_service_account(&self, name: &str) -> Result<User, Error> {
        let email = Self::service_account_email(name);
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
