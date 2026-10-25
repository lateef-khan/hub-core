use reqwest::Method;
use serde::Serialize;

use crate::models::{Group, GroupPermissions};
use crate::{Error, OpenWebUiClient};

#[derive(Serialize)]
struct NewGroup<'a> {
    name: &'a str,
    description: &'a str,
}

/// The body that sets a group's permissions. Open WebUI wants the name and description with it.
#[derive(Serialize)]
struct GroupUpdate<'a> {
    name: &'a str,
    description: &'a str,
    permissions: &'a GroupPermissions,
}

#[derive(Serialize)]
struct UserIds<'a> {
    user_ids: &'a [String],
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

    /// Replaces the group's permissions with `permissions`.
    pub async fn set_permissions(
        &self,
        group: &Group,
        permissions: &GroupPermissions,
    ) -> Result<Group, Error> {
        let url = self
            .client
            .url(&["api", "v1", "groups", "id", &group.id, "update"]);
        let body = GroupUpdate {
            name: &group.name,
            description: &group.description,
            permissions,
        };
        self.client.send(Method::POST, url, &body).await
    }

    /// Adds the users to the group. A user who is in it already stays in it once.
    pub async fn add_users(&self, group: &Group, user_ids: &[String]) -> Result<Group, Error> {
        let url = self
            .client
            .url(&["api", "v1", "groups", "id", &group.id, "users", "add"]);
        self.client
            .send(Method::POST, url, &UserIds { user_ids })
            .await
    }
}
