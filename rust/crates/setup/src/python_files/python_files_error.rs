use std::path::PathBuf;

/// Why the Python files could not be read.
#[derive(Debug, thiserror::Error)]
pub enum PythonFilesError {
    #[error("cannot read {path}: {source}")]
    Read {
        path: PathBuf,
        source: std::io::Error,
    },
    #[error("two tools are called {id}: Hub Core's and the company's, or two files of one folder")]
    Twice { id: String },
}
