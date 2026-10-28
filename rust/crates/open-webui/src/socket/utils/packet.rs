//! The few Engine.IO 4 / Socket.IO 5 packets the socket speaks, one per websocket text frame.
//!
//! Engine.IO: `0` open, `1` close, `2` ping, `3` pong, `4` a Socket.IO packet. Socket.IO (after
//! the `4`): `0` connect, `1` disconnect, `2` event, `3` the answer to an event that asked for one,
//! `4` connect error.

use secrecy::{ExposeSecret, SecretString};
use std::fmt;
use std::time::Duration;

use serde::de::{self, Deserializer, IgnoredAny, SeqAccess, Visitor};
use serde::{Deserialize, Serialize};

use crate::Error;
use crate::socket::SocketEvent;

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
    /// An `events` event, the one Open WebUI sends a chat's progress in.
    Events(Box<SocketEvent>),
    /// The answer to the event numbered `id`: `signed_in` when it holds the user's `{id, name}`,
    /// and not when it is empty, which is how Open WebUI says the token is not a user's.
    Answer {
        id: u64,
        signed_in: bool,
    },
    Other,
}

/// The Engine.IO open packet. Its own `sid` is not needed: the Socket.IO connect reply has the
/// one a completion request names.
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
struct OpenPacket {
    ping_interval: Option<u64>,
    ping_timeout: Option<u64>,
}

#[derive(Deserialize)]
struct ConnectReply {
    sid: String,
}

#[derive(Deserialize)]
struct ConnectError {
    message: Option<String>,
}

#[derive(Serialize)]
struct ConnectAuth<'a> {
    token: &'a str,
}

/// The user Open WebUI names in its answer to `user-join`.
#[derive(Deserialize)]
struct JoinedUser {
    id: String,
    #[allow(dead_code)]
    name: Option<String>,
}

/// An event packet, `["name", payload]`. The payload is read only for `events`; any other
/// event is skipped whatever it holds.
struct EventFrame(Option<SocketEvent>);

impl<'de> Deserialize<'de> for EventFrame {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        deserializer.deserialize_seq(EventFrameVisitor)
    }
}

struct EventFrameVisitor;

impl<'de> Visitor<'de> for EventFrameVisitor {
    type Value = EventFrame;

    fn expecting(&self, formatter: &mut fmt::Formatter) -> fmt::Result {
        formatter.write_str("an event name and its payload")
    }

    fn visit_seq<A: SeqAccess<'de>>(self, mut seq: A) -> Result<EventFrame, A::Error> {
        let name: String = seq
            .next_element()?
            .ok_or_else(|| de::Error::invalid_length(0, &self))?;
        let event = if name == "events" {
            Some(
                seq.next_element::<SocketEvent>()?
                    .ok_or_else(|| de::Error::invalid_length(1, &self))?,
            )
        } else {
            None
        };
        while seq.next_element::<IgnoredAny>()?.is_some() {}
        Ok(EventFrame(event))
    }
}

/// The Socket.IO connect packet for the default namespace; Open WebUI reads the token from it.
pub(crate) fn connect_frame(token: &SecretString) -> Result<String, Error> {
    let auth = ConnectAuth {
        token: token.expose_secret(),
    };
    Ok(format!("40{}", serde_json::to_string(&auth)?))
}

/// The `user-join` event, numbered `id` so its answer can be told: Open WebUI puts the socket in
/// the user's room only for a sign-in token, and answers an empty list for any other.
pub(crate) fn user_join_frame(id: u64, token: &SecretString) -> Result<String, Error> {
    let auth = serde_json::json!({ "auth": { "token": token.expose_secret() } });
    Ok(format!(
        "42{id}[\"user-join\",{}]",
        serde_json::to_string(&auth)?
    ))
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
    let Ok(open) = serde_json::from_str::<OpenPacket>(body) else {
        return Packet::Other;
    };
    Packet::Open {
        ping_interval: Duration::from_millis(open.ping_interval.unwrap_or(25_000)),
        ping_timeout: Duration::from_millis(open.ping_timeout.unwrap_or(20_000)),
    }
}

fn parse_message(body: &str) -> Packet {
    let Some(kind) = body.chars().next() else {
        return Packet::Other;
    };
    let rest = &body[1..];
    match kind {
        '0' => serde_json::from_str::<ConnectReply>(rest)
            .map_or(Packet::Other, |reply| Packet::Connected { sid: reply.sid }),
        '1' => Packet::Disconnected,
        '2' => match serde_json::from_str::<EventFrame>(rest) {
            Ok(EventFrame(Some(event))) => Packet::Events(Box::new(event)),
            _ => Packet::Other,
        },
        '3' => parse_answer(rest),
        '4' => Packet::Refused(
            serde_json::from_str::<ConnectError>(rest)
                .ok()
                .and_then(|refusal| refusal.message)
                .unwrap_or_else(|| rest.to_owned()),
        ),
        _ => Packet::Other,
    }
}

/// `<id>[<arguments>]`, the arguments being what the server's handler returned.
fn parse_answer(body: &str) -> Packet {
    let split = body.find('[').unwrap_or(body.len());
    let Ok(id) = body[..split].parse::<u64>() else {
        return Packet::Other;
    };
    let signed_in = serde_json::from_str::<Vec<JoinedUser>>(&body[split..])
        .is_ok_and(|answers| answers.first().is_some_and(|user| !user.id.is_empty()));
    Packet::Answer { id, signed_in }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::socket::EventData;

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
            parse(r#"42["events",{"chat_id":"c1","data":{"type":"chat:title","data":"X100"}}]"#),
            Packet::Events(Box::new(SocketEvent {
                chat_id: Some("c1".into()),
                message_id: None,
                data: EventData::Other(IgnoredAny),
            }))
        );
    }

    #[test]
    fn connect_frame_puts_the_token_in_the_auth_payload() {
        assert_eq!(
            connect_frame(&SecretString::from("dummy")).unwrap(),
            r#"40{"token":"dummy"}"#
        );
    }

    // The Socket.IO protocol document: an event sent with an id is answered `43<id>[<arguments>]`.
    // Open WebUI's `user-join` returns `{id, name}` for a sign-in token and nothing for any other.
    #[test]
    fn user_join_is_answered_with_the_user_or_with_nothing() {
        assert_eq!(
            parse(r#"431[{"id":"50df4167-47eb-42d6-a416-7d4b6d5d5f5c","name":"hub"}]"#),
            Packet::Answer {
                id: 1,
                signed_in: true
            }
        );
        assert_eq!(
            parse("431[]"),
            Packet::Answer {
                id: 1,
                signed_in: false
            }
        );
    }

    #[test]
    fn user_join_frame_numbers_the_event_and_carries_the_token() {
        assert_eq!(
            user_join_frame(1, &SecretString::from("dummy")).unwrap(),
            r#"421["user-join",{"auth":{"token":"dummy"}}]"#
        );
    }
}
