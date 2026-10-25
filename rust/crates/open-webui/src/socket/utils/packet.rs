//! The few Engine.IO 4 / Socket.IO 5 packets the socket speaks, one per websocket text frame.
//!
//! Engine.IO: `0` open, `1` close, `2` ping, `3` pong, `4` a Socket.IO packet. Socket.IO (after
//! the `4`): `0` connect, `1` disconnect, `2` event, `4` connect error.

use secrecy::{ExposeSecret, SecretString};
use std::time::Duration;

use serde_json::Value;

pub(crate) const PONG: &str = "3";

#[derive(Debug, PartialEq)]
pub(crate) enum Packet {
    Open {
        ping_interval: Duration,
        ping_timeout: Duration,
    },
    Ping,
    Close,
    Connected {
        sid: String,
    },
    Refused(String),
    Disconnected,
    Event {
        name: String,
        payload: Value,
    },
    Other,
}

/// The Socket.IO connect packet for the default namespace; Open WebUI reads the token from it.
pub(crate) fn connect_frame(token: &SecretString) -> String {
    format!(
        "40{}",
        serde_json::json!({ "token": token.expose_secret() })
    )
}

pub(crate) fn parse(frame: &str) -> Packet {
    let Some(kind) = frame.chars().next() else {
        return Packet::Other;
    };
    let body = &frame[1..];
    match kind {
        '0' => parse_open(body),
        '1' => Packet::Close,
        '2' => Packet::Ping,
        '4' => parse_message(body),
        _ => Packet::Other,
    }
}

fn parse_open(body: &str) -> Packet {
    let Ok(open) = serde_json::from_str::<Value>(body) else {
        return Packet::Other;
    };
    let millis =
        |key: &str, default: u64| Duration::from_millis(open[key].as_u64().unwrap_or(default));
    Packet::Open {
        ping_interval: millis("pingInterval", 25_000),
        ping_timeout: millis("pingTimeout", 20_000),
    }
}

fn parse_message(body: &str) -> Packet {
    let Some(kind) = body.chars().next() else {
        return Packet::Other;
    };
    let rest = &body[1..];
    match kind {
        '0' => match serde_json::from_str::<Value>(rest) {
            Ok(connected) => connected["sid"]
                .as_str()
                .map_or(Packet::Other, |sid| Packet::Connected { sid: sid.into() }),
            Err(_) => Packet::Other,
        },
        '1' => Packet::Disconnected,
        '2' => match serde_json::from_str::<Value>(rest) {
            Ok(Value::Array(mut parts)) if !parts.is_empty() => {
                let name = parts.remove(0);
                match (name.as_str(), parts.into_iter().next()) {
                    (Some(name), Some(payload)) => Packet::Event {
                        name: name.into(),
                        payload,
                    },
                    _ => Packet::Other,
                }
            }
            _ => Packet::Other,
        },
        '4' => Packet::Refused(
            serde_json::from_str::<Value>(rest)
                .ok()
                .and_then(|refusal| refusal["message"].as_str().map(str::to_owned))
                .unwrap_or_else(|| rest.to_owned()),
        ),
        _ => Packet::Other,
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::*;

    // The frames below are the examples in the Engine.IO and Socket.IO protocol documents.

    #[test]
    fn open_packet_carries_the_ping_times() {
        let frame = r#"0{"sid":"lv_VI97HAXpY6yYWAAAC","upgrades":["websocket"],"pingInterval":25000,"pingTimeout":20000,"maxPayload":1000000}"#;
        assert_eq!(
            parse(frame),
            Packet::Open {
                ping_interval: Duration::from_millis(25_000),
                ping_timeout: Duration::from_millis(20_000),
            }
        );
    }

    #[test]
    fn ping_and_close_are_single_characters() {
        assert_eq!(parse("2"), Packet::Ping);
        assert_eq!(parse("1"), Packet::Close);
    }

    #[test]
    fn connect_reply_carries_the_sid() {
        assert_eq!(
            parse(r#"40{"sid":"wZX3oN0bSVIhsaknAAAI"}"#),
            Packet::Connected {
                sid: "wZX3oN0bSVIhsaknAAAI".into()
            }
        );
    }

    #[test]
    fn connect_error_carries_its_message() {
        assert_eq!(
            parse(r#"44{"message":"Not authorized"}"#),
            Packet::Refused("Not authorized".into())
        );
    }

    #[test]
    fn event_packet_splits_name_and_payload() {
        assert_eq!(
            parse(r#"42["events",{"chat_id":"c1"}]"#),
            Packet::Event {
                name: "events".into(),
                payload: json!({"chat_id": "c1"}),
            }
        );
    }

    #[test]
    fn connect_frame_puts_the_token_in_the_auth_payload() {
        assert_eq!(
            connect_frame(&SecretString::from("dummy")),
            r#"40{"token":"dummy"}"#
        );
    }
}
