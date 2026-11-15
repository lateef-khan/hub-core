use std::fs;
use std::path::Path;

use open_webui::models::SkillFile;

use super::{Head, split};
use crate::skill_files::{Skill, SkillFilesError};

/// The doc in the one file `file`, named `id`. Open WebUI keeps a skill's text as its `SKILL.md`,
/// so the doc is uploaded under that name.
pub(crate) fn read_doc(id: &str, file: &Path) -> Result<Skill, SkillFilesError> {
    let text = fs::read_to_string(file).map_err(|source| SkillFilesError::Read {
        path: file.to_owned(),
        source,
    })?;
    let mut skill = parse(id, file, &text)?;
    skill.files = vec![SkillFile::text("SKILL.md", text)];
    Ok(skill)
}

/// The head and the text of `text`, read from `path`, as a skill with no files yet.
pub(super) fn parse(id: &str, path: &Path, text: &str) -> Result<Skill, SkillFilesError> {
    let (head, body) = split(text);
    let head: Head = match head {
        Some(yaml) => serde_norway::from_str(yaml).map_err(|source| SkillFilesError::Head {
            path: path.to_owned(),
            source,
        })?,
        None => Head::default(),
    };
    Ok(Skill {
        id: id.to_owned(),
        name: head.name.unwrap_or_else(|| id.to_owned()),
        description: head.description.unwrap_or_default(),
        files: Vec::new(),
        text: body.trim().to_owned(),
    })
}
