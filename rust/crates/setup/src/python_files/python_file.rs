/// One `.py` file. Its id is the file name without `.py`.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PythonFile {
    pub id: String,
    pub code: String,
}
