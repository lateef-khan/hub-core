mod utils;

use reqwest::Method;
use serde::Deserialize;
use serde_json::Value;

use crate::models::{ModelInfo, ModelSpec};
use crate::{Error, OpenWebUiClient};
use utils::body::model_body;

/// Model records.
#[derive(Debug, Clone, Copy)]
pub struct Models<'a> {
    client: &'a OpenWebUiClient,
}

#[derive(Deserialize)]
struct ModelList {
    data: Vec<ModelInfo>,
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

    /// Makes the model record, or updates it when one has the id. Safe to run again.
    pub async fn upsert(&self, spec: &ModelSpec) -> Result<(), Error> {
        let mut url = self.client.url(&["api", "v1", "models", "model"]);
        url.query_pairs_mut().append_pair("id", &spec.id);
        let existing: Option<Value> = self.client.get_optional(url).await?;

        let route: &[&str] = if existing.is_some() {
            &["api", "v1", "models", "model", "update"]
        } else {
            &["api", "v1", "models", "create"]
        };
        let mut url = self.client.url(route);
        if existing.is_some() {
            url.query_pairs_mut().append_pair("id", &spec.id);
        }
        let body = model_body(existing, spec);
        self.client.send_unit(Method::POST, url, &body).await
    }
}
