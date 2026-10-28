/// What the socket server does with the connection that gets the completion request.
#[derive(Clone, Copy)]
pub enum After {
    /// Send the events and keep the connection open.
    StayOpen,
    /// Vanish without a goodbye and without the events, as when the network drops.
    Vanish,
    /// Vanish as above, and send the events on the next connection, a little after it has joined.
    VanishThenReplay,
}
