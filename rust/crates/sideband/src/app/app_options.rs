use tokio_util::task::TaskTracker;

use crate::phone_file::PhoneFile;

/// What the program is set up with besides its clients.
#[derive(Debug, Clone)]
pub struct AppOptions {
    /// The company's `voice/phone.yaml`.
    pub phone: PhoneFile,
    /// What the voice is told to be.
    pub instructions: String,
    /// What the voice says first.
    pub greeting: String,
    /// The number of a caller whose own does not come through.
    pub fallback_number: String,
    /// Where the calls run, so a stop can wait for them to end.
    pub tracker: TaskTracker,
}
