/// A stop for a page marker that never runs out.
pub(crate) const MAX_PAGES: usize = 50;

/// Which of GoTo's hosts a call goes to.
#[derive(Debug, Clone, Copy)]
pub(crate) enum Host {
    Api,
    Admin,
    WebCalls,
}
