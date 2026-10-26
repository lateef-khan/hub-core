use serde::Deserialize;

/// The part of a `SKILL.md` head that setup reads. The head may hold more keys; they are left
/// to the model.
#[derive(Debug, Default, Deserialize)]
pub(crate) struct Head {
    pub name: Option<String>,
    pub description: Option<String>,
}

/// Splits a `SKILL.md` into the YAML between its first two `---` lines and what follows. A file
/// that does not start with `---` has no head.
pub(crate) fn split(text: &str) -> (Option<&str>, &str) {
    let Some(rest) = text
        .strip_prefix("---\n")
        .or_else(|| text.strip_prefix("---\r\n"))
    else {
        return (None, text);
    };
    let mut offset = 0;
    for line in rest.split_inclusive('\n') {
        if line.trim_end() == "---" {
            return (Some(&rest[..offset]), &rest[offset + line.len()..]);
        }
        offset += line.len();
    }
    (None, text)
}

#[cfg(test)]
mod tests {
    use super::*;

    // The Agent Skills format: YAML between two `---` lines, then the instructions.
    #[test]
    fn the_head_is_split_from_the_text() {
        let (head, text) =
            split("---\nname: vat-rules\ndescription: How VAT works\n---\n\n# VAT\n");

        assert_eq!(head, Some("name: vat-rules\ndescription: How VAT works\n"));
        assert_eq!(text, "\n# VAT\n");
    }

    #[test]
    fn a_file_with_no_head_is_all_text() {
        assert_eq!(split("# VAT\n---\nrule\n"), (None, "# VAT\n---\nrule\n"));
    }

    #[test]
    fn a_head_that_is_never_closed_is_all_text() {
        assert_eq!(split("---\nname: x\n"), (None, "---\nname: x\n"));
    }

    #[test]
    fn a_horizontal_rule_in_the_text_is_not_the_end_of_the_head() {
        let (head, text) = split("---\nname: x\n---\nA\n---\nB\n");

        assert_eq!(head, Some("name: x\n"));
        assert_eq!(text, "A\n---\nB\n");
    }

    #[test]
    fn keys_setup_does_not_read_are_ignored() {
        let head: Head =
            serde_norway::from_str("name: x\nlicense: MIT\nallowed-tools: [a]\n").unwrap();

        assert_eq!(head.name.as_deref(), Some("x"));
        assert_eq!(head.description, None);
    }
}
