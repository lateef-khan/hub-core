/// The model gave no words for the note. Nobody is handed over until it writes them.
#[derive(Debug, Clone, Copy, PartialEq, Eq, thiserror::Error)]
#[error("the staff note is blank")]
pub struct BlankNote;
