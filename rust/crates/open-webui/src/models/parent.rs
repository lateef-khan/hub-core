/// Where a new question goes in a chat's tree of messages.
#[derive(Debug, Clone, Copy, Default, PartialEq, Eq)]
pub enum Parent<'a> {
    /// Under the chat's current message: the last one Open WebUI wrote, which may be a reply that
    /// is still being written.
    #[default]
    Current,
    /// Under this message.
    Message(&'a str),
    /// At the start of the chat, under no message.
    Root,
}
