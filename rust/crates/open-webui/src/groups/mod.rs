use reqwest::Method;
use serde::Serialize;

use crate::models::Group;
use crate::{Error, OpenWebUiClient};

#[derive(Serialize)]
struct NewGroup<'a> {
    name: &'a str,
    description: &'a str,
}

/// User groups.
#[derive(Debug, Clone, Copy)]
pub struct Groups<'a> {
    client: &'a OpenWebUiClient,
}

impl<'a> Groups<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    pub async fn list(&self) -> Result<Vec<Group>, Error> {
        self.client
            .get(self.client.url(&["api", "v1", "groups", ""]))
            .await
    }

    /// The group with this name; made when there is none. Safe to run again.
    pub async fn upsert(&self, name: &str) -> Result<Group, Error> {
        if let Some(found) = self
            .list()
            .await?
            .into_iter()
            .find(|group| group.name == name)
        {
            return Ok(found);
        }
        let url = self.client.url(&["api", "v1", "groups", "create"]);
        self.client
            .send(
                Method::POST,
                url,
                &NewGroup {
                    name,
                    description: "",
                },
            )
            .await
    }
}
