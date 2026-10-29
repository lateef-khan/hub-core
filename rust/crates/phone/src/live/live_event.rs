use serde::Deserialize;
use serde_with::{DefaultOnError, serde_as};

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

/// A frame as the session sends it. A reason or a fault in a shape the program does not know is
/// read as missing; the frame itself still counts.
#[serde_as]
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
    Closed {
        #[serde(default)]
        #[serde_as(as = "DefaultOnError")]
        reason: Option<String>,
    },
    #[serde(rename = "session.started")]
    Started,
    #[serde(rename = "error")]
    Error {
        #[serde(default)]
        #[serde_as(as = "DefaultOnError")]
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
                client_event_id: None,
                event_id: Some("event_567".into()),
            }))
        );
    }

    // The error event of OpenAI's Live API reference, which names the cause `client_event_id`.
    #[test]
    fn a_live_error_names_the_command_that_caused_it() {
        let frame = json!({
            "type": "error",
            "event_id": "evt_error_001",
            "error": {
                "type": "invalid_request_error",
                "code": "unknown_parameter",
                "message": "Unknown parameter: 'session.voice'.",
                "param": "session.voice",
                "client_event_id": "evt_invalid_001",
            },
        })
        .to_string();

        let Some(LiveEvent::Error(fault)) = LiveEvent::parse(&frame) else {
            panic!("not an error");
        };
        assert_eq!(
            fault.to_string(),
            "Unknown parameter: 'session.voice'. (type invalid_request_error, code unknown_parameter, param session.voice, event evt_invalid_001)"
        );
    }

    // The reference's error event with `code` and `param` in shapes the program does not know.
    #[test]
    fn an_error_with_odd_parts_is_still_an_error() {
        let frame = json!({
            "event_id": "event_890",
            "type": "error",
            "error": {
                "type": "invalid_request_error",
                "code": 400,
                "message": "The 'type' field is missing.",
                "param": { "name": "type" },
                "event_id": "event_567",
            },
        })
        .to_string();

        assert_eq!(
            LiveEvent::parse(&frame),
            Some(LiveEvent::Error(SessionFault {
                kind: Some("invalid_request_error".into()),
                code: None,
                message: Some("The 'type' field is missing.".into()),
                param: None,
                client_event_id: None,
                event_id: Some("event_567".into()),
            }))
        );
    }

    #[test]
    fn an_error_whose_body_is_null_is_still_an_error() {
        let frame = json!({ "event_id": "event_890", "type": "error", "error": null }).to_string();

        assert_eq!(
            LiveEvent::parse(&frame),
            Some(LiveEvent::Error(SessionFault::default()))
        );
    }

    // The program this one replaces read a reason that is not text as none.
    #[test]
    fn a_close_with_a_reason_that_is_not_text_still_closes() {
        let odd = json!({ "type": "session.closed", "reason": { "code": 1000 } }).to_string();

        assert_eq!(
            LiveEvent::parse(&odd),
            Some(LiveEvent::Closed { reason: None })
        );
    }

    #[test]
    fn audio_and_unknown_events_are_not_read() {
        let audio = json!({ "type": "session.output_audio.delta", "delta": "AAAA" }).to_string();

        assert_eq!(LiveEvent::parse(&audio), None);
        assert_eq!(LiveEvent::parse("not json"), None);
    }
}
