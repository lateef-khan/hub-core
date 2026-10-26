/// What the program is set up with besides its clients.
#[derive(Debug, Clone)]
pub struct AppOptions {
    /// The Web chat inbox; the events of every other inbox are ignored.
    pub website_inbox: u64,
    /// The inbox whose working hours are the office hours; none means always open.
    pub hours_inbox: Option<u64>,
}
