use std::collections::BTreeMap;

use crate::client::{Host, MAX_PAGES};
use crate::models::LineOwner;
use crate::utils::json::{items, text};
use crate::{Error, GoToClient};

/// The most users one Admin page holds.
const ADMIN_PAGE_SIZE: usize = 1000;

/// The account's users: the lines they own and their sign-in emails.
#[derive(Debug, Clone, Copy)]
pub struct Users<'a> {
    client: &'a GoToClient,
}

impl<'a> Users<'a> {
    pub(crate) fn new(client: &'a GoToClient) -> Self {
        Self { client }
    }

    /// Every line in the account and the user who owns it. Needs `users.v1.lines.read`.
    pub async fn line_owners(&self) -> Result<Vec<LineOwner>, Error> {
        let mut url = self.client.url(Host::Api, &["users", "v1", "users"]);
        url.query_pairs_mut()
            .append_pair("accountKey", self.client.account_key()?);

        let mut owners = Vec::new();
        for user in self.client.all_items(url).await? {
            let Some(user_key) = text(&user, &["userKey"]) else {
                continue;
            };
            for line in items(&user, "lines") {
                if let Some(line_id) = text(line, &["id"]) {
                    owners.push(LineOwner {
                        line_id: line_id.to_owned(),
                        extension: text(line, &["number"]).unwrap_or_default().to_owned(),
                        user_key: user_key.to_owned(),
                    });
                }
            }
        }
        Ok(owners)
    }

    /// The sign-in email of every user in the account, by user key. Needs `identity:`.
    pub async fn emails(&self) -> Result<BTreeMap<String, String>, Error> {
        let account_key = self.client.account_key()?;
        let mut emails = BTreeMap::new();
        for page in 0..MAX_PAGES {
            let mut url = self.client.url(
                Host::Admin,
                &["admin", "rest", "v1", "accounts", account_key, "users"],
            );
            url.query_pairs_mut()
                .append_pair("attributes", "key,email")
                .append_pair("offset", &(page * ADMIN_PAGE_SIZE).to_string())
                .append_pair("pageSize", &ADMIN_PAGE_SIZE.to_string());

            let answer = self.client.get(url).await?;
            let mut count = 0;
            for user in items(&answer, "results") {
                count += 1;
                if let (Some(key), Some(email)) = (text(user, &["key"]), text(user, &["email"]))
                    && !email.is_empty()
                {
                    emails.insert(key.to_owned(), email.to_owned());
                }
            }
            if count < ADMIN_PAGE_SIZE {
                return Ok(emails);
            }
        }
        Err(Error::TooManyPages(MAX_PAGES))
    }

    /// The email of the person who owns a phone line, or `None` when the line or its owner's
    /// email is unknown. This reads the whole account every time, so keep the answer for a
    /// while instead of asking per call.
    pub async fn line_owner_email(&self, line_id: &str) -> Result<Option<String>, Error> {
        let owners = self.line_owners().await?;
        let Some(owner) = owners.iter().find(|owner| owner.line_id == line_id) else {
            return Ok(None);
        };
        Ok(self.emails().await?.remove(&owner.user_key))
    }
}
