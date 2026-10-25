//! The private note that tells staff a caller who asked for a person is on the phone. Chatwoot
//! reads each `(mention://user/{id}/{name})` and `(mention://team/{id}/{name})` in a private
//! note and notifies the people it names.

use percent_encoding::{AsciiSet, NON_ALPHANUMERIC, utf8_percent_encode};

/// Everything but letters, digits and `-._~` is escaped, as a name in a URL path must be.
const NAME: &AsciiSet = &NON_ALPHANUMERIC
    .remove(b'-')
    .remove(b'.')
    .remove(b'_')
    .remove(b'~');

/// Writes the note. `outbound` is whether staff placed the call, `number` the caller's number
/// as people read it, `code` the conversation's display id.
pub fn write(outbound: bool, number: &str, code: u64, mentions: &[String]) -> String {
    let line = if outbound {
        format!("📞 Calling {number} now — code {code}.")
    } else {
        format!("📞 {number} is calling now — code {code}.")
    };
    if mentions.is_empty() {
        line
    } else {
        format!("{line} {}", mentions.join(" "))
    }
}

/// A mention of one member of staff.
pub fn mention_user(id: u64, name: &str) -> String {
    format!(
        "[@{name}](mention://user/{id}/{})",
        utf8_percent_encode(name, NAME)
    )
}

/// A mention of a team, which notifies each member.
pub fn mention_team(id: u64, name: &str) -> String {
    format!(
        "[@{name}](mention://team/{id}/{})",
        utf8_percent_encode(name, NAME)
    )
}

#[cfg(test)]
mod tests {
    use super::{mention_team, mention_user, write};

    #[test]
    fn an_inbound_note_names_the_caller_and_the_code() {
        assert_eq!(
            write(false, "+1 201-555-0123", 1, &[]),
            "📞 +1 201-555-0123 is calling now — code 1."
        );
    }

    #[test]
    fn an_outbound_note_says_staff_are_calling() {
        assert_eq!(
            write(true, "+1 201-555-0123", 1, &[]),
            "📞 Calling +1 201-555-0123 now — code 1."
        );
    }

    #[test]
    fn mentions_follow_the_line_after_a_space() {
        let mentions = [mention_user(3, "Dana Test"), mention_team(1, "service")];

        assert_eq!(
            write(false, "+1 201-555-0123", 1, &mentions),
            "📞 +1 201-555-0123 is calling now — code 1. [@Dana Test](mention://user/3/Dana%20Test) [@service](mention://team/1/service)"
        );
    }

    #[test]
    fn a_name_is_escaped_in_the_link_and_kept_in_the_label() {
        assert_eq!(
            mention_team(2, "probe repairs"),
            "[@probe repairs](mention://team/2/probe%20repairs)"
        );
    }
}
