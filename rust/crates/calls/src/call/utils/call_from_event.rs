use goto::models::{CallDirection, CallStateEvent, ParticipantType};

use crate::call::{Call, CallLine};

/// Reads a `call-state` event. A phone-number participant's own `number` is the company's line;
/// the outside party is its `caller` inbound or its `callee` outbound.
pub fn call_from_event(event: &CallStateEvent) -> Call {
    let outbound = event.metadata.direction == Some(CallDirection::Outbound);
    let mut outside_number = None;
    let mut lines = Vec::new();

    for participant in &event.state.participants {
        match &participant.kind {
            ParticipantType::Line(line) => {
                if let Some(line_id) = &line.line_id {
                    lines.push(CallLine {
                        line_id: line_id.clone(),
                        extension: line.extension_number.clone().unwrap_or_default(),
                        status: participant
                            .status
                            .as_ref()
                            .map(|status| status.value.clone())
                            .unwrap_or_default(),
                    });
                }
            }
            ParticipantType::PhoneNumber(phone) if outside_number.is_none() => {
                let outside = if outbound {
                    &phone.callee
                } else {
                    &phone.caller
                };
                outside_number = outside.as_ref().and_then(|party| party.number.clone());
            }
            _ => {}
        }
    }

    Call {
        id: event.metadata.conversation_space_id.clone(),
        state: event.state.kind.clone(),
        outbound,
        outside_number,
        lines,
    }
}

#[cfg(test)]
mod tests {
    use std::path::Path;

    use goto::models::{Notification, NotificationContent};

    use super::call_from_event;
    use crate::call::{Call, CallLine};

    // The recorded call events live with the GoTo SDK's fixtures.
    fn call(name: &str) -> Call {
        let file = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join(format!("../goto/tests/fixtures/{name}.json"));
        let notification: Notification =
            serde_json::from_str(&std::fs::read_to_string(file).unwrap()).unwrap();
        match notification.content {
            NotificationContent::CallState(event) => call_from_event(&event),
            other => panic!("expected a call-state event, got {other:?}"),
        }
    }

    #[test]
    fn inbound_ring_reads_the_caller_and_the_ringing_line() {
        let call = call("call_ringing");

        assert_eq!(call.id, "8a484291-cc5e-31f1-afd2-c9f0eea271d2");
        assert_eq!(call.state, "ACTIVE");
        assert!(!call.outbound);
        assert_eq!(call.outside_number.as_deref(), Some("+12015550123"));
        assert_eq!(
            call.lines,
            [CallLine {
                line_id: "d3d10a08-2269-4872-a904-261c68494270".into(),
                extension: "8625".into(),
                status: "RINGING".into(),
            }]
        );
        assert!(call.lines[0].ringing());
    }

    #[test]
    fn first_event_of_a_call_has_no_line_yet() {
        let call = call("call_starting");

        assert_eq!(call.state, "STARTING");
        assert_eq!(call.outside_number.as_deref(), Some("+12015550123"));
        assert!(call.lines.is_empty());
    }

    #[test]
    fn transfer_rings_only_the_line_it_goes_to() {
        let call = call("call_transfer_ringing");

        assert_eq!(call.lines.len(), 2);
        let ringing: Vec<_> = call.lines.iter().filter(|line| line.ringing()).collect();
        assert_eq!(ringing.len(), 1);
        assert_eq!(ringing[0].extension, "8645");
    }

    #[test]
    fn outbound_call_reads_the_callee() {
        let call = call("call_outbound");

        assert!(call.outbound);
        assert_eq!(call.outside_number.as_deref(), Some("+12015550102"));
        assert_eq!(
            call.lines[0].line_id,
            "ffc88d70-ab57-4b7a-84e4-00242d1334ec"
        );
        assert_eq!(call.lines[0].status, "CONNECTED");
    }
}
