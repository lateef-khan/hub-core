use serde::Deserialize;

/// The `meta` of a skill record.
#[derive(Debug, Clone, PartialEq, Eq, Default, Deserialize)]
pub struct SkillMeta {
    /// Open WebUI shows these as labels on the skill; null reads as none.
    #[serde(default)]
    pub tags: Option<Vec<String>>,
}
