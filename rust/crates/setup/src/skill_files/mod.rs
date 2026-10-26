//! The skills Open WebUI loads on demand and the parts pinned into an agent's instructions, read
//! from Hub Core's folder and the company's. A skill is a folder `<name>/` with a `SKILL.md`.

mod skill;
mod skill_files_error;
mod utils;

use std::collections::BTreeMap;
use std::path::Path;

pub use skill::Skill;
pub use skill_files_error::SkillFilesError;

#[derive(Debug, Clone, Default)]
pub struct SkillFiles {
    skills: BTreeMap<String, Skill>,
}

impl SkillFiles {
    /// `hub_dir/skills/*/` and `company_dir/*/`, by folder name. A folder that is not there holds
    /// none, and a folder inside either that has no `SKILL.md` is not a skill.
    pub fn load(hub_dir: &Path, company_dir: &Path) -> Result<Self, SkillFilesError> {
        let mut skills = BTreeMap::new();
        for dir in [hub_dir.join("skills"), company_dir.to_owned()] {
            for skill in read_folder(&dir)? {
                if let Some(first) = skills.insert(skill.id.clone(), skill) {
                    return Err(SkillFilesError::Twice { id: first.id });
                }
            }
        }
        Ok(Self { skills })
    }

    pub fn get(&self, id: &str) -> Option<&Skill> {
        self.skills.get(id)
    }
}

/// Every folder of `folder` that holds a `SKILL.md`. A folder that is not there holds none.
fn read_folder(folder: &Path) -> Result<Vec<Skill>, SkillFilesError> {
    let read_error = |source| SkillFilesError::Read {
        path: folder.to_owned(),
        source,
    };
    let entries = match std::fs::read_dir(folder) {
        Ok(entries) => entries,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(error) => return Err(read_error(error)),
    };
    let mut skills = Vec::new();
    for entry in entries {
        let entry = entry.map_err(read_error)?;
        if entry.file_type().map_err(read_error)?.is_dir()
            && let Some(id) = entry.file_name().to_str()
            && let Some(skill) = utils::read_skill(id, &entry.path())?
        {
            skills.push(skill);
        }
    }
    Ok(skills)
}

#[cfg(test)]
mod tests;
