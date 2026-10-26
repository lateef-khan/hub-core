use super::SkillFile;

/// A skill as setup wants it.
#[derive(Debug, Clone, PartialEq, Eq, Default)]
pub struct SkillSpec {
    /// Lower-case letters, digits, `-` and `_`.
    pub id: String,
    /// Must be unique among the skills.
    pub name: String,
    /// What the model reads in the list of skills to decide whether to load the skill.
    pub description: String,
    /// Must hold `SKILL.md`.
    pub files: Vec<SkillFile>,
    /// Labels on the skill.
    pub tags: Vec<String>,
    /// Groups that may read the skill.
    pub read_group_ids: Vec<String>,
}
