use serde::Deserialize;

use super::{AccessGrant, SkillMeta};

/// A skill as the skill list shows it. The files are not in the list.
#[derive(Debug, Clone, PartialEq, Eq, Deserialize)]
pub struct SkillSummary {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub description: Option<String>,
    #[serde(default)]
    pub meta: SkillMeta,
    #[serde(default)]
    pub is_active: bool,
    #[serde(default)]
    pub access_grants: Vec<AccessGrant>,
}

impl SkillSummary {
    pub fn has_tag(&self, tag: &str) -> bool {
        self.meta
            .tags
            .iter()
            .flatten()
            .any(|labelled| labelled == tag)
    }
}
