use std::collections::{BTreeMap, BTreeSet};

use crate::client::Host;
use crate::utils::json::text;
use crate::{Error, GoToClient};

const PAGE_SIZE: &str = "100";

/// The account's dial plans, phone numbers and extensions. Needs `voice-admin.v1.read`.
#[derive(Debug, Clone, Copy)]
pub struct VoiceAdmin<'a> {
    client: &'a GoToClient,
}

impl<'a> VoiceAdmin<'a> {
    pub(crate) fn new(client: &'a GoToClient) -> Self {
        Self { client }
    }

    /// Every extension number of the account, such as `1101`.
    pub async fn extension_numbers(&self) -> Result<BTreeSet<String>, Error> {
        Ok(self
            .extensions()
            .await?
            .iter()
            .filter_map(|extension| text(extension, &["number"]))
            .map(str::to_owned)
            .collect())
    }

    /// Every company number and the name of the dial plan it rings. A number that rings a
    /// person's extension, a queue or a ring group is left out.
    pub async fn company_lines(&self) -> Result<BTreeMap<String, String>, Error> {
        let plans: BTreeMap<String, String> = self
            .extensions()
            .await?
            .iter()
            .filter(|extension| text(extension, &["type"]) == Some("DIAL_PLAN"))
            .filter_map(|extension| {
                Some((
                    text(extension, &["id"])?.to_owned(),
                    text(extension, &["name"])?.to_owned(),
                ))
            })
            .collect();

        let mut url = self
            .client
            .url(Host::Api, &["voice-admin", "v1", "phone-numbers"]);
        self.add_account(&mut url)?;
        Ok(self
            .client
            .all_items(url)
            .await?
            .iter()
            .filter_map(|number| {
                let plan = plans.get(text(number, &["routeTo", "id"])?)?;
                Some((text(number, &["number"])?.to_owned(), plan.clone()))
            })
            .collect())
    }

    async fn extensions(&self) -> Result<Vec<serde_json::Value>, Error> {
        let mut url = self
            .client
            .url(Host::Api, &["voice-admin", "v1", "extensions"]);
        self.add_account(&mut url)?;
        self.client.all_items(url).await
    }

    fn add_account(&self, url: &mut url::Url) -> Result<(), Error> {
        url.query_pairs_mut()
            .append_pair("accountKey", self.client.account_key()?)
            .append_pair("pageSize", PAGE_SIZE);
        Ok(())
    }
}
