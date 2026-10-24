/// Which token a call carries.
#[derive(Debug, Clone, Copy)]
pub(crate) enum Auth {
    User,
    Platform,
}
