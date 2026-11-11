use reqwest::Method;
use serde::{Deserialize, Serialize};

use super::ModelRecord;
use super::utils::body::{grants, model_body};
use super::utils::current::is_current;
use crate::models::{AccessGrant, ModelInfo, ModelSpec};
use crate::{Error, OpenWebUiClient};

/// Model records.
#[derive(Debug, Clone, Copy)]
pub struct Models<'a> {
    client: &'a OpenWebUiClient,
}

#[derive(Deserialize)]
struct ModelList {
    data: Vec<ModelInfo>,
}

/// The body that sets who may read a model.
#[derive(Serialize)]
struct AccessForm<'a> {
    id: &'a str,
    access_grants: Vec<AccessGrant>,
}

#[derive(Deserialize)]
struct RecordId {
    id: String,
}

/// The body that removes a model.
#[derive(Serialize)]
struct DeleteForm<'a> {
    id: &'a str,
}

impl<'a> Models<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    /// The models the token's user may use. Open WebUI keeps a cache of this list and the
    /// inlet filters read it, so call this after changing a model.
    pub async fn list(&self) -> Result<Vec<ModelInfo>, Error> {
        let list: ModelList = self.client.get(self.client.url(&["api", "models"])).await?;
        Ok(list.data)
    }

    /// The ids of every model record, hidden ones included. This is an administrator's call.
    pub async fn record_ids(&self) -> Result<Vec<String>, Error> {
        let records: Vec<RecordId> = self
            .client
            .get(self.client.url(&["api", "v1", "models", "all"]))
            .await?;

        Ok(records.into_iter().map(|record| record.id).collect())
    }

    /// Removes the model record. A record that is already gone is not an error.
    pub async fn delete(&self, id: &str) -> Result<(), Error> {
        let url = self.client.url(&["api", "v1", "models", "model", "delete"]);
        match self
            .client
            .send_unit(Method::POST, url, &DeleteForm { id })
            .await
        {
            Err(error) if error.is_not_found() => Ok(()),
            result => result,
        }
    }

    /// Makes the model record, or updates it when one has the id. Safe to run again: a record
    /// that already holds everything the spec names is not written.
    pub async fn upsert(&self, spec: &ModelSpec) -> Result<(), Error> {
        let mut url = self.client.url(&["api", "v1", "models", "model"]);
        url.query_pairs_mut().append_pair("id", &spec.id);
        let existing: Option<ModelRecord> = self.client.get_optional(url).await?;
        if existing
            .as_ref()
            .is_some_and(|saved| is_current(saved, spec))
        {
            return Ok(());
        }

        let route: &[&str] = if existing.is_some() {
            &["api", "v1", "models", "model", "update"]
        } else {
            &["api", "v1", "models", "create"]
        };
        let mut url = self.client.url(route);
        if existing.is_some() {
            url.query_pairs_mut().append_pair("id", &spec.id);
        }
        let saved_grants = existing.as_ref().map(|saved| saved.access_grants.clone());
        let body = model_body(existing, spec);
        self.client.send_unit(Method::POST, url, &body).await?;

        // An update leaves the grants alone (a create sets them), so a saved model whose readers
        // differ gets its own call.
        let wanted = grants(spec);
        if saved_grants.is_some_and(|saved| !AccessGrant::same_set(&saved, &wanted)) {
            let form = AccessForm {
                id: &spec.id,
                access_grants: wanted,
            };
            self.client
                .send_unit(
                    Method::POST,
                    self.client
                        .url(&["api", "v1", "models", "model", "access", "update"]),
                    &form,
                )
                .await?;
        }
        Ok(())
    }
}
