use goto::models::{Call, CallLine};

/// The lines to tell about a call. Inbound, the ones ringing. Outbound, every staff line: the
/// caller's own line never rings, it goes straight to answered.
pub fn lines_to_tell(call: &Call) -> Vec<&CallLine> {
    call.lines
        .iter()
        .filter(|line| call.outbound || line.ringing())
        .collect()
}

#[cfg(test)]
mod tests {
    use goto::models::{Call, CallLine};

    use super::lines_to_tell;

    fn line(id: &str, status: &str) -> CallLine {
        CallLine {
            line_id: id.into(),
            extension: "8625".into(),
            status: status.into(),
        }
    }

    fn call(outbound: bool) -> Call {
        Call {
            id: "call-1".into(),
            state: "ACTIVE".into(),
            outbound,
            outside_number: Some("+12015550123".into()),
            lines: vec![
                line("a", "RINGING"),
                line("b", "CONNECTED"),
                line("c", "DISCONNECTING"),
            ],
        }
    }

    #[test]
    fn an_inbound_call_tells_the_lines_that_ring() {
        let call = call(false);

        let told: Vec<&str> = lines_to_tell(&call)
            .iter()
            .map(|line| line.line_id.as_str())
            .collect();

        assert_eq!(told, ["a"]);
    }

    #[test]
    fn an_outbound_call_tells_every_staff_line() {
        let call = call(true);

        assert_eq!(lines_to_tell(&call).len(), 3);
    }
}
