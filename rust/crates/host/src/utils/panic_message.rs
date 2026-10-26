use std::any::Any;

/// The text of a panic, which is a `&str` or a `String` unless the code panicked with something
/// else.
pub(crate) fn panic_message(payload: Box<dyn Any + Send>) -> String {
    match payload.downcast::<&str>() {
        Ok(text) => (*text).to_owned(),
        Err(payload) => match payload.downcast::<String>() {
            Ok(text) => *text,
            Err(_) => "a panic with no text".to_owned(),
        },
    }
}

#[cfg(test)]
mod tests {
    use super::panic_message;

    #[test]
    fn a_literal_a_formatted_text_and_another_payload_are_all_told() {
        let literal = std::panic::catch_unwind(|| panic!("literal")).unwrap_err();
        let formatted = std::panic::catch_unwind(|| panic!("{} {}", "with", 1)).unwrap_err();
        let other = std::panic::catch_unwind(|| std::panic::panic_any(7u8)).unwrap_err();

        assert_eq!(panic_message(literal), "literal");
        assert_eq!(panic_message(formatted), "with 1");
        assert_eq!(panic_message(other), "a panic with no text");
    }
}
