use serde::Serialize;

const MODEL: &str = "gpt-live-1";
const VOICE: &str = "marin";

/// The `session` of a session start or of a call's accept: the model, its instructions, the
/// voice, and delegation to the program.
#[derive(Debug, Clone, PartialEq, Serialize)]
pub struct SessionConfig {
    model: &'static str,
    instructions: String,
    audio: Audio,
    delegation: Delegation,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
struct Audio {
    /// A phone line brings its own format; a direct session has to name one.
    #[serde(skip_serializing_if = "Option::is_none")]
    format: Option<AudioFormat>,
    output: Output,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
struct AudioFormat {
    #[serde(rename = "type")]
    kind: &'static str,
    rate: u32,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
struct Output {
    voice: &'static str,
}

#[derive(Debug, Clone, PartialEq, Serialize)]
struct Delegation {
    #[serde(rename = "type")]
    kind: &'static str,
}

impl SessionConfig {
    /// A session on a phone line.
    pub fn new(instructions: impl Into<String>) -> Self {
        Self {
            model: MODEL,
            instructions: instructions.into(),
            audio: Audio {
                format: None,
                output: Output { voice: VOICE },
            },
            delegation: Delegation { kind: "client" },
        }
    }

    /// A direct session, whose audio is 24 kHz PCM both ways.
    pub fn direct(instructions: impl Into<String>) -> Self {
        let mut session = Self::new(instructions);
        session.audio.format = Some(AudioFormat {
            kind: "audio/pcm",
            rate: 24_000,
        });
        session
    }
}
