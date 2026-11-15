//! The docs Open WebUI loads on demand and the parts pinned into an agent's instructions, read
//! from Hub Core's folder and the company's.
//!
//! A doc is one of two things, and its id comes from where it is, with `/` between the folder
//! names written as `-`:
//!
//! - a Markdown file in a tree folder: `company/hours.md` is `company-hours`. A folder's own doc
//!   is `index.md`: `service/index.md` is `service`.
//! - a skill folder, which holds a `SKILL.md` and any supporting files: `tax/vat/SKILL.md` is
//!   `tax-vat`, and `vat/SKILL.md` is `vat`. Everything under a skill folder belongs to that skill.

mod skill;
mod skill_files_error;
mod utils;

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use crate::agents_file::is_skill_name;

pub use skill::Skill;
pub use skill_files_error::SkillFilesError;

/// The file a skill folder holds its text in.
const SKILL_FILE: &str = "SKILL.md";
/// The file that is a tree folder's own doc.
const INDEX_FILE: &str = "index.md";

#[derive(Debug, Clone, Default)]
pub struct SkillFiles {
    skills: BTreeMap<String, Skill>,
}

impl SkillFiles {
    /// The company's doc folder beside `agents.yaml`: `docs/` when it is there, else `skills/`.
    pub fn company_dir(agents_dir: &Path) -> PathBuf {
        let docs = agents_dir.join("docs");
        if docs.is_dir() {
            docs
        } else {
            agents_dir.join("skills")
        }
    }

    /// Every doc under `hub_dir/skills` and `company_dir`, by id. A folder that is not there holds
    /// none. Two docs with one id are an error, wherever each is.
    pub fn load(hub_dir: &Path, company_dir: &Path) -> Result<Self, SkillFilesError> {
        let mut skills = BTreeMap::new();
        let mut paths: BTreeMap<String, PathBuf> = BTreeMap::new();
        for dir in [hub_dir.join("skills"), company_dir.to_owned()] {
            for (path, skill) in read_folder(&dir)? {
                if let Some(first) = paths.insert(skill.id.clone(), path.clone()) {
                    return Err(SkillFilesError::Twice {
                        id: skill.id,
                        first,
                        second: path,
                    });
                }
                skills.insert(skill.id.clone(), skill);
            }
        }
        Ok(Self { skills })
    }

    pub fn get(&self, id: &str) -> Option<&Skill> {
        self.skills.get(id)
    }
}

/// Every doc under `root`, each with the path of the file that holds its text. A folder that is
/// not there holds none.
fn read_folder(root: &Path) -> Result<Vec<(PathBuf, Skill)>, SkillFilesError> {
    let mut docs = Vec::new();
    match walk(root, "", &mut docs) {
        Err(SkillFilesError::Read { source, .. })
            if source.kind() == std::io::ErrorKind::NotFound && !root.exists() =>
        {
            Ok(Vec::new())
        }
        Err(error) => Err(error),
        Ok(()) => Ok(docs),
    }
}

/// The docs in the tree folder `dir`, whose own id is `prefix` (empty at the root).
fn walk(dir: &Path, prefix: &str, docs: &mut Vec<(PathBuf, Skill)>) -> Result<(), SkillFilesError> {
    let read_error = |source| SkillFilesError::Read {
        path: dir.to_owned(),
        source,
    };
    let mut entries = Vec::new();
    for entry in std::fs::read_dir(dir).map_err(read_error)? {
        entries.push(entry.map_err(read_error)?);
    }
    entries.sort_by_key(std::fs::DirEntry::file_name);

    for entry in entries {
        let name = entry.file_name();
        let Some(name) = name.to_str() else { continue };
        let kind = entry.file_type().map_err(read_error)?;
        if kind.is_dir() {
            let id = join(prefix, name);
            if let Some(skill) = utils::read_skill(&id, &entry.path())? {
                docs.push((entry.path().join(SKILL_FILE), skill));
            } else {
                walk(&entry.path(), &id, docs)?;
            }
        } else if kind.is_file() {
            push_doc_file(&entry.path(), name, prefix, docs)?;
        }
    }
    Ok(())
}

/// The doc in the file `path`, named `name`, in the tree folder whose id is `prefix`.
fn push_doc_file(
    path: &Path,
    name: &str,
    prefix: &str,
    docs: &mut Vec<(PathBuf, Skill)>,
) -> Result<(), SkillFilesError> {
    let Some(stem) = name.strip_suffix(".md") else {
        return Ok(());
    };

    let id = if name == INDEX_FILE {
        prefix.to_owned()
    } else {
        join(prefix, stem)
    };

    // A file whose id no agent could list, such as a `README.md`, is for people. An
    // `index.md` at the root has no id, for the root has no name.
    if is_skill_name(&id) {
        docs.push((path.to_owned(), utils::read_doc(&id, path)?));
    }
    Ok(())
}

fn join(prefix: &str, name: &str) -> String {
    if prefix.is_empty() {
        name.to_owned()
    } else {
        format!("{prefix}-{name}")
    }
}

#[cfg(test)]
mod tests;
