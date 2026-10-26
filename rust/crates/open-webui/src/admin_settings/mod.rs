use reqwest::Method;

use crate::models::{AdminConfig, ChatsConfig, RetrievalConfig, TasksConfig};
use crate::{Error, OpenWebUiClient};

/// The fields of the admin settings that only a person's sign-in session may write.
const MFA_FIELDS: [&str; 3] = [
    "ENABLE_MFA",
    "MFA_ALLOW_OAUTH_BYPASS",
    "MFA_ALLOW_TRUSTED_HEADER_BYPASS",
];

/// The administrator's settings of Open WebUI. A write needs an administrator's token.
///
/// Open WebUI reads each of these from its database after the first start, so an environment
/// variable only seeds a new database. These calls change a database that already exists.
#[derive(Debug, Clone, Copy)]
pub struct AdminSettings<'a> {
    client: &'a OpenWebUiClient,
}

impl<'a> AdminSettings<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    pub async fn admin_config(&self) -> Result<AdminConfig, Error> {
        self.client
            .get(self.client.url(&["api", "v1", "auths", "admin", "config"]))
            .await
    }

    /// Posts the whole object, so read it with [`Self::admin_config`] and change what you mean to.
    ///
    /// The multi-factor settings are not posted: Open WebUI changes them only for a person's
    /// sign-in session and answers 403 to an API key that sends them, even unchanged.
    pub async fn set_admin_config(&self, config: &AdminConfig) -> Result<(), Error> {
        let mut config = config.clone();
        for field in MFA_FIELDS {
            config.extra.remove(field);
        }
        let url = self.client.url(&["api", "v1", "auths", "admin", "config"]);
        self.client.send_unit(Method::POST, url, &config).await
    }

    pub async fn retrieval_config(&self) -> Result<RetrievalConfig, Error> {
        self.client
            .get(self.client.url(&["api", "v1", "retrieval", "config"]))
            .await
    }

    /// Writes only the fields that are `Some`.
    pub async fn update_retrieval_config(&self, config: &RetrievalConfig) -> Result<(), Error> {
        let url = self
            .client
            .url(&["api", "v1", "retrieval", "config", "update"]);
        self.client.send_unit(Method::POST, url, config).await
    }

    pub async fn chats_config(&self) -> Result<ChatsConfig, Error> {
        self.client
            .get(self.client.url(&["api", "v1", "chats", "config"]))
            .await
    }

    /// Posts the whole object, so read it with [`Self::chats_config`] and change what you mean to.
    pub async fn set_chats_config(&self, config: &ChatsConfig) -> Result<(), Error> {
        let url = self.client.url(&["api", "v1", "chats", "config"]);
        self.client.send_unit(Method::POST, url, config).await
    }

    pub async fn tasks_config(&self) -> Result<TasksConfig, Error> {
        self.client
            .get(self.client.url(&["api", "v1", "tasks", "config"]))
            .await
    }

    /// Posts the whole object, so read it with [`Self::tasks_config`] and change what you mean to.
    pub async fn set_tasks_config(&self, config: &TasksConfig) -> Result<(), Error> {
        let url = self.client.url(&["api", "v1", "tasks", "config", "update"]);
        self.client.send_unit(Method::POST, url, config).await
    }
}
