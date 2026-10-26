use std::fs;
use std::path::Path;

use base64::Engine;
use base64::engine::general_purpose::STANDARD;
use open_webui::models::SkillFile;

use super::{Head, split};
use crate::skill_files::{Skill, SkillFilesError};

/// The skill in the folder `dir`, named `id`; none when the folder has no `SKILL.md`.
pub(crate) fn read_skill(id: &str, dir: &Path) -> Result<Option<Skill>, SkillFilesError> {
    let root = dir.join("SKILL.md");
    let text = match fs::read_to_string(&root) {
        Ok(text) => text,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(None),
        Err(source) => return Err(SkillFilesError::Read { path: root, source }),
    };
    let (head, body) = split(&text);
    let head: Head = match head {
        Some(yaml) => serde_norway::from_str(yaml).map_err(|source| SkillFilesError::Head {
            path: root.clone(),
            source,
        })?,
        None => Head::default(),
    };
    let mut files = Vec::new();
    collect(dir, "", &mut files)?;
    files.sort_by(|a, b| a.path.cmp(&b.path));
    Ok(Some(Skill {
        id: id.to_owned(),
        name: head.name.unwrap_or_else(|| id.to_owned()),
        description: head.description.unwrap_or_default(),
        files,
        text: body.trim().to_owned(),
    }))
}

/// Every regular file under `dir`, by its path from the skill's folder with `/` between names.
/// A link is not followed.
fn collect(dir: &Path, prefix: &str, files: &mut Vec<SkillFile>) -> Result<(), SkillFilesError> {
    let read_error = |source| SkillFilesError::Read {
        path: dir.to_owned(),
        source,
    };
    for entry in fs::read_dir(dir).map_err(read_error)? {
        let entry = entry.map_err(read_error)?;
        let name = entry.file_name().to_string_lossy().into_owned();
        let path = format!("{prefix}{name}");
        let kind = entry.file_type().map_err(read_error)?;
        if kind.is_dir() {
            collect(&entry.path(), &format!("{path}/"), files)?;
        } else if kind.is_file() {
            let bytes = fs::read(entry.path()).map_err(read_error)?;
            files.push(match String::from_utf8(bytes) {
                Ok(text) if !text.contains('\0') => SkillFile::text(path, text),
                Ok(text) => SkillFile::base64(path, STANDARD.encode(text)),
                Err(error) => SkillFile::base64(path, STANDARD.encode(error.into_bytes())),
            });
        }
    }
    Ok(())
}
