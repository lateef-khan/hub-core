use std::collections::BTreeMap;

use reqwest::Method;
use serde::Serialize;
use url::Url;

use crate::client::Auth;
use crate::models::{AccountRole, AccountUser, AttributeValue, NewUser, SsoLink, User, UserToken};
use crate::{ChatwootClient, Error};

#[derive(Serialize)]
struct CustomAttributes<'a> {
    custom_attributes: &'a BTreeMap<String, AttributeValue>,
}

#[derive(Serialize)]
struct Membership {
    user_id: u64,
    #[serde(skip_serializing_if = "Option::is_none")]
    role: Option<AccountRole>,
}

/// Chatwoot's Platform API: users, their place in the account, and sign-in links. Every call
/// but [`Platform::find_user_by_email`] needs the client to have a platform token.
#[derive(Debug, Clone, Copy)]
pub struct Platform<'a> {
    client: &'a ChatwootClient,
}

impl<'a> Platform<'a> {
    pub(crate) fn new(client: &'a ChatwootClient) -> Self {
        Self { client }
    }

    /// The account member with this email, if any. The Platform API cannot search users and
    /// its member list holds no emails, so this reads the account's agent list with the user
    /// token, not the platform token. A user outside the account is not found.
    pub async fn find_user_by_email(&self, email: &str) -> Result<Option<User>, Error> {
        let members = self.client.account_users().list().await?;
        Ok(members
            .into_iter()
            .find(|member| {
                member
                    .email
                    .as_deref()
                    .is_some_and(|found| found.eq_ignore_ascii_case(email))
            })
            .map(|member| User {
                id: member.id,
                name: member.name,
                email: member.email,
            }))
    }

    /// Makes a user. When the email already has one, Chatwoot answers with that user and
    /// keeps its password.
    pub async fn create_user(&self, user: &NewUser) -> Result<User, Error> {
        let url = self.client.platform_url("users");
        self.client
            .send(Method::POST, url, Auth::Platform, user)
            .await
    }

    /// Sets these custom attributes on a user the Platform App made.
    pub async fn update_user_custom_attributes(
        &self,
        user_id: u64,
        attributes: BTreeMap<String, AttributeValue>,
    ) -> Result<User, Error> {
        let url = self.client.platform_url(&format!("users/{user_id}"));
        self.client
            .send(
                Method::PATCH,
                url,
                Auth::Platform,
                &CustomAttributes {
                    custom_attributes: &attributes,
                },
            )
            .await
    }

    /// Adds the user to this account. On a member it answers the same as the first time.
    pub async fn add_to_account(
        &self,
        user_id: u64,
        role: AccountRole,
    ) -> Result<AccountUser, Error> {
        self.client
            .send(
                Method::POST,
                self.account_users_url(),
                Auth::Platform,
                &Membership {
                    user_id,
                    role: Some(role),
                },
            )
            .await
    }

    pub async fn remove_from_account(&self, user_id: u64) -> Result<(), Error> {
        self.client
            .send_unit(
                Method::DELETE,
                self.account_users_url(),
                Auth::Platform,
                &Membership {
                    user_id,
                    role: None,
                },
            )
            .await
    }

    /// A one-time sign-in link for the user.
    pub async fn login_link(&self, user_id: u64) -> Result<Url, Error> {
        let url = self.client.platform_url(&format!("users/{user_id}/login"));
        let link: SsoLink = self.client.get(url, Auth::Platform).await?;
        Ok(link.url)
    }

    /// The access token of a user the Platform App made.
    pub async fn user_token(&self, user_id: u64) -> Result<UserToken, Error> {
        let url = self.client.platform_url(&format!("users/{user_id}/token"));
        self.client
            .send(Method::POST, url, Auth::Platform, &())
            .await
    }

    fn account_users_url(&self) -> Url {
        self.client.platform_url(&format!(
            "accounts/{}/account_users",
            self.client.account_id()
        ))
    }
}
