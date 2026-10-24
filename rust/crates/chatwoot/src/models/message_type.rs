use std::fmt;

use serde::de::{self, Visitor};
use serde::{Deserialize, Deserializer, Serialize, Serializer};

/// Who a message is from. Chatwoot sends the number (0 to 3) in answers and takes the word
/// in requests; this reads either.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum MessageType {
    Incoming,
    Outgoing,
    Activity,
    Template,
}

impl MessageType {
    fn word(self) -> &'static str {
        match self {
            Self::Incoming => "incoming",
            Self::Outgoing => "outgoing",
            Self::Activity => "activity",
            Self::Template => "template",
        }
    }
}

impl Serialize for MessageType {
    fn serialize<S: Serializer>(&self, serializer: S) -> Result<S::Ok, S::Error> {
        serializer.serialize_str(self.word())
    }
}

impl<'de> Deserialize<'de> for MessageType {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        struct MessageTypeVisitor;

        impl Visitor<'_> for MessageTypeVisitor {
            type Value = MessageType;

            fn expecting(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
                f.write_str("a message type, as a number from 0 to 3 or as a word")
            }

            fn visit_u64<E: de::Error>(self, number: u64) -> Result<MessageType, E> {
                match number {
                    0 => Ok(MessageType::Incoming),
                    1 => Ok(MessageType::Outgoing),
                    2 => Ok(MessageType::Activity),
                    3 => Ok(MessageType::Template),
                    other => Err(E::custom(format!("unknown message type {other}"))),
                }
            }

            fn visit_str<E: de::Error>(self, word: &str) -> Result<MessageType, E> {
                match word {
                    "incoming" => Ok(MessageType::Incoming),
                    "outgoing" => Ok(MessageType::Outgoing),
                    "activity" => Ok(MessageType::Activity),
                    "template" => Ok(MessageType::Template),
                    other => Err(E::custom(format!("unknown message type {other}"))),
                }
            }
        }

        deserializer.deserialize_any(MessageTypeVisitor)
    }
}
