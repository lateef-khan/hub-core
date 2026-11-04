use reqwest::Method;
use serde::{Deserialize, Serialize};

use crate::models::{AccessGrant, SkillFile, SkillSpec, SkillSummary};
use crate::{Error, OpenWebUiClient};

/// Skills: instructions a model loads when a task calls for them. A person's models list the
/// skills the person may read, so who may read a skill decides who can load it.
#[derive(Debug, Clone, Copy)]
pub struct Skills<'a> {
    client: &'a OpenWebUiClient,
}

/// A saved skill, without its files.
#[derive(Deserialize)]
struct Saved {
    version_id: String,
    #[serde(flatten)]
    summary: SkillSummary,
}

/// A skill as the export gives it: with its files.
#[derive(Deserialize)]
struct Exported {
    files: Vec<SkillFile>,
}

/// The body of a skill create or update.
#[derive(Serialize)]
struct Form<'a> {
    id: &'a str,
    name: &'a str,
    description: &'a str,
    files: &'a [SkillFile],
    meta: FormMeta<'a>,
    is_active: bool,
    access_grants: Vec<AccessGrant>,
    /// Open WebUI wants the version that was read, so a change made in between is not lost.
    #[serde(skip_serializing_if = "Option::is_none")]
    expected_version_id: Option<&'a str>,
}

/// The body that sets who may read a skill.
#[derive(Serialize)]
struct AccessForm<'a> {
    access_grants: &'a [AccessGrant],
}

#[derive(Serialize)]
struct FormMeta<'a> {
    tags: &'a [String],
}

impl<'a> Skills<'a> {
    pub(crate) fn new(client: &'a OpenWebUiClient) -> Self {
        Self { client }
    }

    /// Every skill, for an administrator.
    pub async fn list(&self) -> Result<Vec<SkillSummary>, Error> {
        self.client
            .get(self.client.url(&["api", "v1", "skills", ""]))
            .await
    }

    /// Makes the skill, or updates it when one has the id, with these groups as its readers. A
    /// skill that is already as asked is not written.
    pub async fn upsert(&self, spec: &SkillSpec) -> Result<(), Error> {
        let mut files = spec.files.clone();
        files.sort_by(|a, b| a.path.cmp(&b.path));
        let grants: Vec<AccessGrant> = spec
            .read_group_ids
            .iter()
            .map(AccessGrant::group_read)
            .collect();

        let existing: Option<Saved> = self
            .client
            .get_optional(self.client.url(&["api", "v1", "skills", "id", &spec.id]))
            .await?;
        let Some(saved) = existing else {
            let body = form(spec, &files, grants, None);
            return self
                .client
                .send_unit(
                    Method::POST,
                    self.client.url(&["api", "v1", "skills", "create"]),
                    &body,
                )
                .await;
        };

        if self.is_current(&saved, spec, &files, &grants).await? {
            return Ok(());
        }
        let readers_differ = !AccessGrant::same_set(&saved.summary.access_grants, &grants);
        let access = AccessForm {
            access_grants: &grants,
        };
        let body = form(spec, &files, grants.clone(), Some(&saved.version_id));
        self.client
            .send_unit(
                Method::POST,
                self.client
                    .url(&["api", "v1", "skills", "id", &spec.id, "update"]),
                &body,
            )
            .await?;

        // An update leaves the grants alone (a create sets them), so readers that differ get
        // their own call.
        if readers_differ {
            self.client
                .send_unit(
                    Method::POST,
                    self.client
                        .url(&["api", "v1", "skills", "id", &spec.id, "access", "update"]),
                    &access,
                )
                .await?;
        }
        Ok(())
    }

    /// Deletes the skill and its grants.
    pub async fn delete(&self, id: &str) -> Result<(), Error> {
        self.client
            .send_unit(
                Method::DELETE,
                self.client
                    .url(&["api", "v1", "skills", "id", id, "delete"]),
                &(),
            )
            .await
    }

    /// Whether the saved skill already holds everything the spec names. The files are in the
    /// export only, so that is asked last.
    async fn is_current(
        &self,
        saved: &Saved,
        spec: &SkillSpec,
        files: &[SkillFile],
        grants: &[AccessGrant],
    ) -> Result<bool, Error> {
        let summary = &saved.summary;
        let saved_tags = summary.meta.tags.clone().unwrap_or_default();
        if summary.name != spec.name
            || summary.description.clone().unwrap_or_default() != spec.description
            || !summary.is_active
            || saved_tags != spec.tags
            || !AccessGrant::same_set(&summary.access_grants, grants)
        {
            return Ok(false);
        }
        let mut url = self.client.url(&["api", "v1", "skills", "export"]);
        url.query_pairs_mut()
            .append_pair("ids", &spec.id)
            .append_pair("format", "json");
        let exported: Exported = self.client.get(url).await?;
        Ok(exported.files == files)
    }
}

fn form<'a>(
    spec: &'a SkillSpec,
    files: &'a [SkillFile],
    access_grants: Vec<AccessGrant>,
    expected_version_id: Option<&'a str>,
) -> Form<'a> {
    Form {
        id: &spec.id,
        name: &spec.name,
        description: &spec.description,
        files,
        meta: FormMeta { tags: &spec.tags },
        is_active: true,
        access_grants,
        expected_version_id,
    }
}
