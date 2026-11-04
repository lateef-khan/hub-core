use serde::Deserialize;

#[derive(Deserialize)]
struct Typed {
    #[serde(rename = "type")]
    kind: Option<String>,
}

/// The type of an event of the live session, such as `session.delegation.created`. None for a
/// frame that is not JSON, and for one with no type. Nothing else of the frame is read, so the
/// words of a call never reach a log through it.
pub fn event_type(frame: &str) -> Option<String> {
    serde_json::from_str::<Typed>(frame).ok()?.kind
}

#[cfg(test)]
mod tests {
    use super::event_type;

    #[test]
    fn the_type_is_the_events_name() {
        assert_eq!(
            event_type(
                r#"{"type":"session.delegation.created","delegation":{"id":"item_EcP5CXnXPBiP6aHd574Yg"}}"#
            )
            .as_deref(),
            Some("session.delegation.created")
        );
    }

    #[test]
    fn a_frame_with_no_type_or_no_json_has_none() {
        assert_eq!(event_type(r#"{"delta":"AAAA"}"#), None);
        assert_eq!(event_type("not json"), None);
    }
}
