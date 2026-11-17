use chatwoot::ChatwootClient;
use tokio_util::task::TaskTracker;

use crate::phone_file::PhoneFile;

/// What the program is set up with besides the clients that ask and find.
#[derive(Debug, Clone)]
pub struct AppOptions {
    /// The agent bot's Chatwoot client. What a call writes into its conversation is the bot's,
    /// not a person's: Chatwoot names the sender from the token.
    pub bot: ChatwootClient,
    /// The company's `voice/phone.yaml`.
    pub phone: PhoneFile,
    /// The Chatwoot inbox the calls are written in: the one the inbox file says `phone` for.
    pub phone_inbox: u64,
    /// What the voice is told to be.
    pub instructions: String,
    /// What the voice says first.
    pub greeting: String,
    /// The number of a caller whose own does not come through.
    pub fallback_number: String,
    /// Where the calls run, so a stop can wait for them to end.
    pub tracker: TaskTracker,
}
