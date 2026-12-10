/// What one pass of [`crate::Sessions::sweep`] did.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct SweepPass {
    /// How many sessions went.
    pub deleted: usize,
    /// The page the next pass starts at, or none when this pass read the list to its end.
    pub next_page: Option<u32>,
}
