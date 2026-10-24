use reqwest::Method;
use serde_json::{Value, json};

use crate::models::User;
use crate::{Error, OpenWebUiClient, Secret};

const ROLE: &str = "user";
const DEFAULT_IMAGE: &str = "/user.png";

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
        let found: Value = self.client.get(url).await?;
        // The list comes bare or as `{users: [...], total}`, by version.
        let users = match found {
            Value::Array(users) => users,
            Value::Object(mut page) => match page.remove("users") {
                Some(Value::Array(users)) => users,
                _ => Vec::new(),
            },
            _ => Vec::new(),
        };
        for user in users {
            let user: User = serde_json::from_value(user)?;
            // The query matches parts of names too; only the exact address is the account.
            if user.email.eq_ignore_ascii_case(email) {
                return Ok(Some(user));
            }
        }
        Ok(None)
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
            return self.update(&existing, name, None).await;
        }
        let url = self.client.url(&["api", "v1", "auths", "add"]);
        self.client
            .send(
                Method::POST,
                url,
                &json!({
                    "name": name,
                    "email": email,
                    "password": random_password().expose(),
                    "role": ROLE,
                    "profile_image_url": DEFAULT_IMAGE,
                }),
            )
            .await
    }

    /// Sets the user's name and role, and its password when given.
    pub(crate) async fn update(
        &self,
        user: &User,
        name: &str,
        password: Option<&Secret>,
    ) -> Result<User, Error> {
        let url = self.client.url(&["api", "v1", "users", &user.id, "update"]);
        self.client
            .send(
                Method::POST,
                url,
                &json!({
                    "name": name,
                    "email": user.email,
                    "role": ROLE,
                    "profile_image_url": user.profile_image_url.as_deref().unwrap_or(DEFAULT_IMAGE),
                    "password": password,
                }),
            )
            .await
    }
}

pub(crate) fn random_password() -> Secret {
    Secret::new(format!(
        "{}{}",
        uuid::Uuid::new_v4().simple(),
        uuid::Uuid::new_v4().simple()
    ))
}
