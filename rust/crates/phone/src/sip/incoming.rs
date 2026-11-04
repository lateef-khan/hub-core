use std::collections::HashMap;

use serde::Deserialize;
use serde_with::{DefaultOnError, VecSkipError, serde_as};

/// The events that announce a call. The first is the live API's own, the second the realtime
/// API's.
const INCOMING: [&str; 2] = ["live.transport.incoming", "realtime.call.incoming"];

/// A webhook event as OpenAI posts it.
#[derive(Deserialize)]
struct Event {
    #[serde(rename = "type")]
    kind: String,
    #[serde(default)]
    data: EventData,
}

/// A part in a shape the program does not know is read as missing, and an odd header is
/// skipped, so the call is still answered.
#[serde_as]
#[derive(Default, Deserialize)]
struct EventData {
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    call_id: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    session_id: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError<VecSkipError<_>>")]
    sip_headers: Vec<SipHeader>,
}

#[serde_as]
#[derive(Deserialize)]
struct SipHeader {
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    name: Option<String>,
    #[serde(default)]
    #[serde_as(as = "DefaultOnError")]
    value: Option<String>,
}

/// A call that is ringing the program.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Incoming {
    pub call_id: String,
    /// The SIP headers, by lower-case name. A header sent twice holds both values, joined by `, `.
    pub headers: HashMap<String, String>,
}

impl Incoming {
    /// `{ type, data: { call_id | session_id, sip_headers: [{ name, value }] } }`. None for any
    /// other event, and for a body that is not JSON.
    pub fn read(body: &[u8]) -> Option<Self> {
        let event: Event = serde_json::from_slice(body).ok()?;
        if !INCOMING.contains(&event.kind.as_str()) {
            return None;
        }
        let call_id = event.data.call_id.or(event.data.session_id)?;
        let mut headers: HashMap<String, String> = HashMap::new();
        for header in event.data.sip_headers {
            let (Some(name), Some(value)) = (header.name, header.value) else {
                continue;
            };
            headers
                .entry(name.to_ascii_lowercase())
                .and_modify(|kept| *kept = format!("{kept}, {value}"))
                .or_insert(value);
        }
        Some(Self { call_id, headers })
    }

    /// The user part of the `From` address: `"Name" <sip:+12015550142@host>;tag=1` gives
    /// `+12015550142`.
    pub fn from_user(&self) -> Option<String> {
        let from = self.headers.get("from")?;
        let start = from.find("sip:").or_else(|| from.find("tel:"))? + 4;
        let user: String = from[start..]
            .chars()
            .take_while(|c| !"@;>".contains(*c))
            .collect();
        (!user.is_empty()).then_some(user)
    }

    /// The host part of the `From` address, with its port if it has one: `"Name"
    /// <sip:+12015550142@bridge.example:5060;x=1>` gives `bridge.example:5060`. The phone bridge
    /// sends the call, so this is the bridge's own address.
    pub fn from_host(&self) -> Option<String> {
        let from = self.headers.get("from")?;
        let start = from
            .find("sips:")
            .map(|at| at + 5)
            .or_else(|| from.find("sip:").map(|at| at + 4))?;
        let uri: String = from[start..]
            .chars()
            .take_while(|c| !";>? \t,".contains(*c))
            .collect();
        let host = uri.rsplit_once('@').map_or(uri.as_str(), |(_, host)| host);

        (!host.is_empty()).then(|| host.to_owned())
    }

    pub fn header(&self, name: &str) -> Option<&str> {
        self.headers
            .get(&name.to_ascii_lowercase())
            .map(String::as_str)
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::Incoming;

    fn event(kind: &str, headers: &serde_json::Value) -> Vec<u8> {
        json!({ "type": kind, "data": { "call_id": "call_abc", "sip_headers": headers } })
            .to_string()
            .into_bytes()
    }

    #[test]
    fn both_incoming_event_types_are_read() {
        for kind in ["realtime.call.incoming", "live.transport.incoming"] {
            let incoming = Incoming::read(&event(kind, &json!([]))).unwrap();

            assert_eq!(incoming.call_id, "call_abc");
        }
    }

    #[test]
    fn a_session_id_stands_in_for_a_call_id() {
        let body = json!({ "type": "live.transport.incoming", "data": { "session_id": "sess_9" } })
            .to_string();

        assert_eq!(Incoming::read(body.as_bytes()).unwrap().call_id, "sess_9");
    }

    #[test]
    fn any_other_event_is_not_a_call() {
        let body =
            json!({ "type": "response.completed", "data": { "call_id": "call_abc" } }).to_string();

        assert_eq!(Incoming::read(body.as_bytes()), None);
        assert_eq!(Incoming::read(b"not json"), None);
    }

    // RFC 3261 section 8.1.1.3: the From header of a request.
    #[test]
    fn the_caller_is_the_user_part_of_the_from_header() {
        let headers = json!([
            { "name": "From", "value": "\"Alice\" <sip:+12015550142@atlanta.example.com>;tag=1928301774" },
            { "name": "X-GoTo-Call-Id", "value": "9f2a" },
        ]);
        let incoming = Incoming::read(&event("realtime.call.incoming", &headers)).unwrap();

        assert_eq!(incoming.from_user().as_deref(), Some("+12015550142"));
        assert_eq!(incoming.header("x-goto-call-id"), Some("9f2a"));
        assert_eq!(incoming.header("X-GoTo-Call-Id"), Some("9f2a"));
    }

    #[test]
    fn a_from_header_with_a_tel_uri_and_a_header_sent_twice() {
        let headers = json!([
            { "name": "from", "value": "<tel:+12015550143>" },
            { "name": "Via", "value": "one" },
            { "name": "via", "value": "two" },
        ]);
        let incoming = Incoming::read(&event("realtime.call.incoming", &headers)).unwrap();

        assert_eq!(incoming.from_user().as_deref(), Some("+12015550143"));
        assert_eq!(incoming.header("via"), Some("one, two"));
    }

    #[test]
    fn null_sip_headers_still_ring() {
        let incoming = Incoming::read(&event("realtime.call.incoming", &json!(null))).unwrap();

        assert_eq!(incoming.call_id, "call_abc");
        assert_eq!(incoming.from_user(), None);
    }

    // The RFC 3261 From header next to a header whose value is not text, and one that is not a
    // header at all.
    #[test]
    fn an_odd_header_is_skipped_and_the_others_are_read() {
        let headers = json!([
            { "name": "From", "value": "\"Alice\" <sip:+12015550142@atlanta.example.com>;tag=1928301774" },
            { "name": "X-GoTo-Call-Id", "value": 9 },
            "Via: one",
        ]);
        let incoming = Incoming::read(&event("realtime.call.incoming", &headers)).unwrap();

        assert_eq!(incoming.from_user().as_deref(), Some("+12015550142"));
        assert_eq!(incoming.headers.len(), 1);
    }

    // RFC 3261 section 8.1.1.3 and 19.1.1: the host of the From address, and its port.
    #[test]
    fn the_bridge_is_the_host_of_the_from_header() {
        let host_of = |from: &str| {
            let headers = json!([{ "name": "From", "value": from }]);

            Incoming::read(&event("realtime.call.incoming", &headers))
                .unwrap()
                .from_host()
        };

        assert_eq!(
            host_of("\"Alice\" <sip:+12015550142@atlanta.example.com>;tag=1928301774").as_deref(),
            Some("atlanta.example.com")
        );
        assert_eq!(
            host_of("<sip:alice@pc33.atlanta.com:5060;transport=tcp>").as_deref(),
            Some("pc33.atlanta.com:5060")
        );
        assert_eq!(
            host_of("<sips:bridge.example>").as_deref(),
            Some("bridge.example")
        );
        assert_eq!(host_of("<tel:+12015550143>"), None);
    }

    #[test]
    fn no_from_header_means_no_caller() {
        let incoming = Incoming::read(&event("realtime.call.incoming", &json!([]))).unwrap();

        assert_eq!(incoming.from_user(), None);
        assert_eq!(incoming.from_host(), None);
    }
}
