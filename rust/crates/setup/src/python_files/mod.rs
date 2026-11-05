//! The Python tools and filters Open WebUI runs, read from Hub Core's folder and the company's.

mod python_file;
mod python_files_error;

use std::path::{Path, PathBuf};

pub use python_file::PythonFile;
pub use python_files_error::PythonFilesError;

#[derive(Debug, Clone, Default)]
pub struct PythonFiles {
    /// `hub_dir/tools/*.py` and the company's `*.py`, by id.
    pub tools: Vec<PythonFile>,
    /// `hub_dir/filters/*.py`. Each applies to every model.
    pub filters: Vec<PythonFile>,
    /// The company's `*.py` filters. Each applies only to the agents that name it.
    pub company_filters: Vec<PythonFile>,
}

impl PythonFiles {
    pub fn load(
        hub_dir: &Path,
        company_tools: Option<&PathBuf>,
        company_filters: Option<&PathBuf>,
    ) -> Result<Self, PythonFilesError> {
        let mut tools = read_folder(&hub_dir.join("tools"))?;
        if let Some(folder) = company_tools {
            tools.extend(read_folder(folder)?);
        }
        refuse_twice(&mut tools)?;

        let filters = read_folder(&hub_dir.join("filters"))?;
        let company_filters = match company_filters {
            Some(folder) => read_folder(folder)?,
            None => Vec::new(),
        };
        // Both kinds are Open WebUI functions, so an id is taken once across them.
        let mut all_filters: Vec<PythonFile> =
            filters.iter().chain(&company_filters).cloned().collect();
        refuse_twice(&mut all_filters)?;

        Ok(Self {
            tools,
            filters,
            company_filters,
        })
    }

    pub fn tool(&self, id: &str) -> Option<&PythonFile> {
        self.tools.iter().find(|tool| tool.id == id)
    }

    pub fn company_filter(&self, id: &str) -> Option<&PythonFile> {
        self.company_filters.iter().find(|filter| filter.id == id)
    }
}

/// Sorts the files by id and refuses two with one id.
fn refuse_twice(files: &mut [PythonFile]) -> Result<(), PythonFilesError> {
    files.sort_by(|a, b| a.id.cmp(&b.id));
    match files.windows(2).find(|pair| pair[0].id == pair[1].id) {
        Some(pair) => Err(PythonFilesError::Twice {
            id: pair[0].id.clone(),
        }),
        None => Ok(()),
    }
}

/// Every `*.py` of the folder, by file name. A folder that is not there holds none.
fn read_folder(folder: &Path) -> Result<Vec<PythonFile>, PythonFilesError> {
    let read_error = |source| PythonFilesError::Read {
        path: folder.to_owned(),
        source,
    };
    let entries = match std::fs::read_dir(folder) {
        Ok(entries) => entries,
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(Vec::new()),
        Err(error) => return Err(read_error(error)),
    };
    let mut files = Vec::new();
    for entry in entries {
        let path = entry.map_err(read_error)?.path();
        if path.extension().is_some_and(|extension| extension == "py")
            && let Some(id) = path.file_stem().and_then(|stem| stem.to_str())
        {
            let code = std::fs::read_to_string(&path).map_err(|source| PythonFilesError::Read {
                path: path.clone(),
                source,
            })?;
            files.push(PythonFile {
                id: id.to_owned(),
                code,
            });
        }
    }
    files.sort_by(|a, b| a.id.cmp(&b.id));
    Ok(files)
}

#[cfg(test)]
mod tests;
