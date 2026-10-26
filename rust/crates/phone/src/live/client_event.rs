use serde::Serialize;

use super::SessionConfig;

/// An event the program sends to the live session.
#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(tag = "type")]
pub enum ClientEvent {
    #[serde(rename = "session.start")]
    SessionStart { session: SessionConfig },
    /// A frame of the caller's audio, base64.
    #[serde(rename = "session.input_audio.append")]
    InputAudioAppend { audio: String },
    #[serde(rename = "session.close")]
    SessionClose,
    /// Words for the voice to read to the caller. The delegation is sent as null for words that
    /// answer none.
    #[serde(rename = "session.commentary.append")]
    CommentaryAppend {
        delegation_id: Option<String>,
        content: String,
    },
    /// Notes only the voice sees.
    #[serde(rename = "session.thinking.append")]
    ThinkingAppend {
        delegation_id: Option<String>,
        content: String,
    },
}
