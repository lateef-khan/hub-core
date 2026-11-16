/// What the program is set up with besides its clients.
#[derive(Debug, Clone)]
pub struct AppOptions {
    /// The Web chat inbox; the events of every other inbox are ignored.
    pub website_inbox: u64,
}
