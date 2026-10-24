/// What the socket server does once it has sent the events.
#[derive(Clone, Copy)]
pub enum After {
    /// Keep the connection open and say nothing more.
    StayOpen,
    /// Vanish without a goodbye, as when Open WebUI restarts.
    Vanish,
}
