use uuid::Uuid;

/// The point id of a linked card: a version 5 uuid of `prefix + card id` in the URL namespace.
pub(crate) fn link_id(prefix: &str, card_id: &str) -> Uuid {
    Uuid::new_v5(
        &Uuid::NAMESPACE_URL,
        format!("{prefix}{card_id}").as_bytes(),
    )
}

#[cfg(test)]
mod tests {
    use super::link_id;

    // Python: uuid.uuid5(uuid.NAMESPACE_URL, "kb:x80-console")
    #[test]
    fn link_id_is_uuid5_of_prefixed_card_id() {
        assert_eq!(
            link_id("kb:", "x80-console").to_string(),
            "ea9b05ce-ef21-50f5-b6d9-adc8a8dde7b1"
        );
    }
}
