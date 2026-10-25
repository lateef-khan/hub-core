use std::collections::BTreeMap;

use chatwoot::models::AttributeValue;

/// The contact fields worth saving: keys the account defines, with a value that is not blank.
/// A key Chatwoot does not define would be refused or ignored; a blank one would wipe a value.
pub fn kept_fields(
    given: &BTreeMap<String, String>,
    defined: &[String],
) -> BTreeMap<String, AttributeValue> {
    given
        .iter()
        .filter(|(key, value)| defined.contains(key) && !value.trim().is_empty())
        .map(|(key, value)| (key.clone(), AttributeValue::from(value.trim())))
        .collect()
}

#[cfg(test)]
mod tests {
    use std::collections::BTreeMap;

    use chatwoot::models::AttributeValue;

    use super::kept_fields;

    #[test]
    fn only_defined_keys_with_a_value_are_kept_and_trimmed() {
        let given = BTreeMap::from([
            ("probe_serial".to_owned(), " SN123 ".to_owned()),
            ("not_a_field".to_owned(), "x".to_owned()),
            ("blank_field".to_owned(), "  ".to_owned()),
        ]);
        let defined = ["probe_serial".to_owned(), "blank_field".to_owned()];

        let kept = kept_fields(&given, &defined);

        assert_eq!(
            kept,
            BTreeMap::from([("probe_serial".to_owned(), AttributeValue::from("SN123"))])
        );
    }
}
