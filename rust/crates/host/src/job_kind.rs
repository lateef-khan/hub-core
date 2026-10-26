/// What a job does when it returns.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum JobKind {
    /// A loop that is not meant to end. If it returns it is started again.
    Forever,
    /// Work to do once. When it returns it is done and is not run again; when it panics it is
    /// run again.
    Once,
}
