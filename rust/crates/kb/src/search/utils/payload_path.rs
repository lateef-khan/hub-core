use std::collections::HashMap;

use qdrant_client::qdrant::{Value, value::Kind};

/// The value at a dotted payload path: `source.title` walks into `source`. The paths come from
/// the company's YAML file, so the card's shape is not a struct: the walk is over Qdrant's own
/// typed values.
pub(crate) fn read<'a>(payload: &'a HashMap<String, Value>, path: &str) -> Option<&'a Value> {
    let mut keys = path.split('.');
    let mut value = payload.get(keys.next()?)?;
    for key in keys {
        value = match value.kind.as_ref()? {
            Kind::StructValue(object) => object.fields.get(key)?,
            _ => return None,
        };
    }
    Some(value)
}

pub(crate) fn text(value: &Value) -> Option<&str> {
    match value.kind.as_ref()? {
        Kind::StringValue(text) => Some(text),
        _ => None,
    }
}

/// The members of a list value; nothing for any other kind.
pub(crate) fn members(value: &Value) -> &[Value] {
    match value.kind.as_ref() {
        Some(Kind::ListValue(list)) => &list.values,
        _ => &[],
    }
}

/// A facet holds a value when it is that string, or a list that has it.
pub(crate) fn holds(facet: Option<&Value>, wanted: &str) -> bool {
    let Some(facet) = facet else {
        return false;
    };
    text(facet) == Some(wanted) || members(facet).iter().any(|item| text(item) == Some(wanted))
}

#[cfg(test)]
mod tests {
    use qdrant_client::Payload;
    use serde_json::json;

    use super::*;

    fn payload(json: serde_json::Value) -> HashMap<String, Value> {
        Payload::try_from(json).unwrap().into()
    }

    #[test]
    fn a_dotted_path_walks_into_objects() {
        let payload = payload(json!({ "source": { "title": "Owner's manual" } }));

        assert_eq!(
            read(&payload, "source.title").and_then(text),
            Some("Owner's manual")
        );
        assert_eq!(read(&payload, "source.page"), None);
    }

    #[test]
    fn a_facet_holds_a_string_or_a_list_member() {
        let payload = payload(json!({
            "one": "x80-2021",
            "many": ["x80-2021", "x80-2022"],
            "other": ["x80-2021"],
        }));

        assert!(holds(read(&payload, "one"), "x80-2021"));
        assert!(holds(read(&payload, "many"), "x80-2022"));
        assert!(!holds(read(&payload, "other"), "x80-2022"));
        assert!(!holds(read(&payload, "missing"), "x80-2021"));
    }
}
