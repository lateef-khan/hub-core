use serde::Deserialize;

use super::SessionFault;

/// An event of the live session that the program acts on. Audio and the events it has no use for
/// are not read.
#[derive(Debug, Clone, PartialEq)]
pub enum LiveEvent {
    /// Words of the caller's transcript.
    CallerWords(String),
    /// Words of the voice's transcript.
    VoiceWords(String),
    /// The voice hands the caller's words to the backend.
    Delegation { id: String },
    /// The voice has taken the append that was sent with this event id.
    Appended { event_id: String },
    /// The session is over.
    Closed { reason: Option<String> },
    /// The session is up. Only a session the program starts itself says so.
    Started,
    /// The session reports a fault.
    Error(SessionFault),
}

/// A frame as the session sends it.
#[derive(Deserialize)]
#[serde(tag = "type")]
enum Frame {
    #[serde(rename = "session.input_transcript.delta")]
    InputTranscriptDelta { delta: String },
    #[serde(rename = "session.output_transcript.delta")]
    OutputTranscriptDelta { delta: String },
    #[serde(rename = "session.delegation.created")]
    DelegationCreated { delegation: DelegationRef },
    #[serde(rename = "session.commentary.appended")]
    CommentaryAppended { client_event_id: String },
    #[serde(rename = "session.closed")]
    Closed { reason: Option<String> },
    #[serde(rename = "session.started")]
    Started,
    #[serde(rename = "error")]
    Error {
        #[serde(default)]
        error: SessionFault,
    },
    #[serde(other)]
    Other,
}

#[derive(Deserialize)]
struct DelegationRef {
    id: String,
}

impl LiveEvent {
    /// Reads one text frame. None for a frame that is not JSON and for an event of no use.
    pub fn parse(frame: &str) -> Option<Self> {
        Some(match serde_json::from_str(frame).ok()? {
            Frame::InputTranscriptDelta { delta } => Self::CallerWords(delta),
            Frame::OutputTranscriptDelta { delta } => Self::VoiceWords(delta),
            Frame::DelegationCreated { delegation } => Self::Delegation { id: delegation.id },
            Frame::CommentaryAppended { client_event_id } => Self::Appended {
                event_id: client_event_id,
            },
            Frame::Closed { reason } => Self::Closed { reason },
            Frame::Started => Self::Started,
            Frame::Error { error } => Self::Error(error),
            Frame::Other => return None,
        })
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::{LiveEvent, SessionFault};

    #[test]
    fn a_delegation_names_its_id() {
        let frame = json!({
            "type": "session.delegation.created",
            "delegation": { "id": "item_EcP5CXnXPBiP6aHd574Yg" },
        })
        .to_string();

        assert_eq!(
            LiveEvent::parse(&frame),
            Some(LiveEvent::Delegation {
                id: "item_EcP5CXnXPBiP6aHd574Yg".into()
            })
        );
    }

    #[test]
    fn transcript_deltas_are_the_two_sides_of_the_call() {
        let caller = json!({ "type": "session.input_transcript.delta", "delta": "Hi" }).to_string();
        let voice =
            json!({ "type": "session.output_transcript.delta", "delta": "Hello" }).to_string();

        assert_eq!(
            LiveEvent::parse(&caller),
            Some(LiveEvent::CallerWords("Hi".into()))
        );
        assert_eq!(
            LiveEvent::parse(&voice),
            Some(LiveEvent::VoiceWords("Hello".into()))
        );
    }

    #[test]
    fn an_append_is_acknowledged_by_the_event_id_it_was_sent_with() {
        let frame =
            json!({ "type": "session.commentary.appended", "client_event_id": "c4" }).to_string();

        assert_eq!(
            LiveEvent::parse(&frame),
            Some(LiveEvent::Appended {
                event_id: "c4".into()
            })
        );
    }

    // The error event of OpenAI's realtime API reference.
    #[test]
    fn an_error_carries_its_body() {
        let frame = json!({
            "event_id": "event_890",
            "type": "error",
            "error": {
                "type": "invalid_request_error",
                "code": "invalid_event",
                "message": "The 'type' field is missing.",
                "param": null,
                "event_id": "event_567",
            },
        })
        .to_string();

        assert_eq!(
            LiveEvent::parse(&frame),
            Some(LiveEvent::Error(SessionFault {
                kind: Some("invalid_request_error".into()),
                code: Some("invalid_event".into()),
                message: Some("The 'type' field is missing.".into()),
                param: None,
                event_id: Some("event_567".into()),
            }))
        );
    }

    #[test]
    fn audio_and_unknown_events_are_not_read() {
        let audio = json!({ "type": "session.output_audio.delta", "delta": "AAAA" }).to_string();

        assert_eq!(LiveEvent::parse(&audio), None);
        assert_eq!(LiveEvent::parse("not json"), None);
    }
}
