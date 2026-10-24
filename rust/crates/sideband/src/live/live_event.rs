use serde_json::Value;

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
    Error(Value),
}

impl LiveEvent {
    /// Reads one text frame. None for a frame that is not JSON and for an event of no use.
    pub fn parse(frame: &str) -> Option<Self> {
        let event: Value = serde_json::from_str(frame).ok()?;
        let text = |value: &Value| value.as_str().map(str::to_owned);
        match event["type"].as_str()? {
            "session.input_transcript.delta" => text(&event["delta"]).map(Self::CallerWords),
            "session.output_transcript.delta" => text(&event["delta"]).map(Self::VoiceWords),
            "session.delegation.created" => {
                text(&event["delegation"]["id"]).map(|id| Self::Delegation { id })
            }
            "session.commentary.appended" => {
                text(&event["client_event_id"]).map(|event_id| Self::Appended { event_id })
            }
            "session.closed" => Some(Self::Closed {
                reason: text(&event["reason"]),
            }),
            "session.started" => Some(Self::Started),
            "error" => Some(Self::Error(event["error"].clone())),
            _ => None,
        }
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::LiveEvent;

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

    #[test]
    fn audio_and_unknown_events_are_not_read() {
        let audio = json!({ "type": "session.output_audio.delta", "delta": "AAAA" }).to_string();

        assert_eq!(LiveEvent::parse(&audio), None);
        assert_eq!(LiveEvent::parse("not json"), None);
    }
}
