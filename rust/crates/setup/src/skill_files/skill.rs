use open_webui::models::SkillFile;

/// One folder `skills/<id>/`: `SKILL.md` and any supporting files.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Skill {
    /// The folder name.
    pub id: String,
    /// The `name` in the head of `SKILL.md`; the folder name when it has none.
    pub name: String,
    /// The `description` in the head of `SKILL.md`: what the model reads to decide whether to load
    /// the skill. Empty when it has none.
    pub description: String,
    /// `SKILL.md` and the supporting files, by path in the folder, in path order.
    pub files: Vec<SkillFile>,
    /// What `SKILL.md` says after its head, with the space around it taken off.
    pub text: String,
}
