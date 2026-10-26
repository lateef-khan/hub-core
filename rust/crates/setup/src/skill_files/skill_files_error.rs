use std::path::PathBuf;

/// Why the skill files could not be read.
#[derive(Debug, thiserror::Error)]
pub enum SkillFilesError {
    #[error("cannot read {path}: {source}")]
    Read {
        path: PathBuf,
        source: std::io::Error,
    },
    #[error("the head of {path} is not valid: {source}")]
    Head {
        path: PathBuf,
        source: serde_norway::Error,
    },
    #[error("two skills are called {id}: Hub Core's and the company's")]
    Twice { id: String },
}
