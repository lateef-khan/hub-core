use serde_json::Value;

/// The value at a dotted payload path: `source.title` walks into `source`.
pub(crate) fn read<'a>(payload: &'a Value, path: &str) -> Option<&'a Value> {
    path.split('.')
        .try_fold(payload, |value, key| value.get(key))
}

/// A facet holds a value when it is that string, or a list that has it.
pub(crate) fn holds(facet: Option<&Value>, wanted: &str) -> bool {
    match facet {
        Some(Value::String(text)) => text == wanted,
        Some(Value::Array(items)) => items.iter().any(|item| item.as_str() == Some(wanted)),
        _ => false,
    }
}

#[cfg(test)]
mod tests {
    use serde_json::json;

    use super::{holds, read};

    #[test]
    fn a_dotted_path_walks_into_objects() {
        let payload = json!({ "source": { "title": "Owner's manual" } });

        assert_eq!(
            read(&payload, "source.title"),
            Some(&json!("Owner's manual"))
        );
        assert_eq!(read(&payload, "source.page"), None);
    }

    #[test]
    fn a_facet_holds_a_string_or_a_list_member() {
        assert!(holds(Some(&json!("x80-2021")), "x80-2021"));
        assert!(holds(Some(&json!(["x80-2021", "x80-2022"])), "x80-2022"));
        assert!(!holds(Some(&json!(["x80-2021"])), "x80-2022"));
        assert!(!holds(None, "x80-2021"));
    }
}
