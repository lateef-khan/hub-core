use std::path::PathBuf;

use secrecy::SecretString;

/// What a scripted call needs besides the program.
#[derive(Debug, Clone)]
pub struct CallerOptions {
    /// OpenAI's key.
    pub openai_key: SecretString,
    /// The folder of the `.pcm` lines (PCM16, 24 kHz, mono).
    pub audio_dir: PathBuf,
    /// The number the call is written under in Chatwoot.
    pub number: String,
    /// What the voice is told to be.
    pub instructions: String,
}
