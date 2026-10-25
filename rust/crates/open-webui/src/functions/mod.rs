mod utils;

use reqwest::Method;
use serde::Deserialize;
use serde_json::{Value, json};

use crate::models::AccessGrant;
use crate::{Error, OpenWebUiClient};
use utils::frontmatter;

/// Python tools and filters. Open WebUI reads which one a file is from its code.
#[derive(Debug, Clone, Copy)]
pub struct Functions<'a> {
    client: &'a OpenWebUiClient,
}

#[derive(Deserialize)]
struct Flags {
    #[serde(default)]
    is_active: bool,
    #[serde(default)]
    is_global: bool,
}

/// A saved filter: its code and flags.
#[derive(Deserialize)]
struct SavedFilter {
    #[serde(default)]
    content: String,
    #[serde(flatten)]
    flags: Flags,
}

/// A saved tool: its code and who may use it.
#[derive(Deserialize)]
struct SavedTool {
    #[serde(default)]
    content: String,
    #[serde(default)]
    access_grants: Vec<AccessGrant>,
}

impl<'a> Functions<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    /// Makes the tool, or updates its code when one has the id. Who may use it stays as it is.
    /// A tool that is already as asked is not written.
    pub async fn upsert_tool(&self, id: &str, python: &str) -> Result<(), Error> {
        self.upsert_tool_with_grants(id, python, None).await
    }

    /// Like [`Functions::upsert_tool`], and lets exactly these groups use the tool. A tool that
    /// no group may use is invisible to everyone but its owner, models included.
    pub async fn upsert_tool_for_groups(
        &self,
        id: &str,
        python: &str,
        group_ids: &[String],
    ) -> Result<(), Error> {
        let grants = group_ids.iter().map(AccessGrant::group_read).collect();
        self.upsert_tool_with_grants(id, python, Some(grants)).await
    }

    /// Makes the filter, or updates its code when one has the id, then turns it on. `global`
    /// applies it to every model; otherwise it applies to the models that name it. A filter
    /// that is already as asked is not written.
    pub async fn upsert_filter(&self, id: &str, python: &str, global: bool) -> Result<(), Error> {
        let existing: Option<SavedFilter> = self
            .client
            .get_optional(self.client.url(&["api", "v1", "functions", "id", id]))
            .await?;
        if let Some(saved) = &existing
            && saved.content == python
            && saved.flags.is_active
            && saved.flags.is_global == global
        {
            return Ok(());
        }
        let route: &[&str] = if existing.is_some() {
            &["api", "v1", "functions", "id", id, "update"]
        } else {
            &["api", "v1", "functions", "create"]
        };
        let saved: Value = self
            .client
            .send(Method::POST, self.client.url(route), &form(id, python))
            .await?;

        let flags: Flags = serde_json::from_value(saved)?;
        if !flags.is_active {
            self.toggle(id, "toggle").await?;
        }
        if flags.is_global != global {
            self.toggle(id, "global").await?;
        }
        Ok(())
    }

    async fn upsert_tool_with_grants(
        &self,
        id: &str,
        python: &str,
        grants: Option<Vec<AccessGrant>>,
    ) -> Result<(), Error> {
        let existing: Option<SavedTool> = self
            .client
            .get_optional(self.client.url(&["api", "v1", "tools", "id", id]))
            .await?;
        let grants = grants.or_else(|| existing.as_ref().map(|saved| saved.access_grants.clone()));
        if let Some(saved) = &existing
            && saved.content == python
            && grants
                .as_deref()
                .is_none_or(|grants| AccessGrant::same_set(&saved.access_grants, grants))
        {
            return Ok(());
        }
        let mut body = form(id, python);
        if let Some(grants) = grants {
            body["access_grants"] = json!(grants);
        }
        let route: &[&str] = if existing.is_some() {
            &["api", "v1", "tools", "id", id, "update"]
        } else {
            &["api", "v1", "tools", "create"]
        };
        self.client
            .send_unit(Method::POST, self.client.url(route), &body)
            .await
    }

    /// `toggle` flips on/off; `global` flips whether the filter applies to every model.
    async fn toggle(&self, id: &str, which: &str) -> Result<(), Error> {
        let route: &[&str] = if which == "global" {
            &["api", "v1", "functions", "id", id, "toggle", "global"]
        } else {
            &["api", "v1", "functions", "id", id, "toggle"]
        };
        self.client
            .send_unit(Method::POST, self.client.url(route), &())
            .await
    }
}

/// The body of a tool or function create or update.
fn form(id: &str, python: &str) -> Value {
    let front = frontmatter::parse(python);
    json!({
        "id": id,
        "name": front.title.unwrap_or_else(|| id.to_owned()),
        "content": python,
        "meta": { "description": front.description.unwrap_or_default(), "manifest": {} },
    })
}
