use crate::{AnsweredBy, ListedInbox};

/// Reads the inbox file's text. An error is the line number, from 1, and what is wrong with it.
///
/// The text is split on tabs with no quoting, the same way `just chatwoot setup` reads it, so
/// both read a line alike.
pub(crate) fn parse(text: &str) -> Result<Vec<ListedInbox>, (usize, String)> {
    let mut listed: Vec<ListedInbox> = Vec::new();

    for (index, line) in text.lines().enumerate() {
        let number = index + 1;
        let line = line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }

        let inbox = parse_line(line).map_err(|reason| (number, reason))?;

        if listed.iter().any(|earlier| earlier.name == inbox.name) {
            return Err((
                number,
                format!("the inbox '{}' is listed twice", inbox.name),
            ));
        }
        if inbox.answered_by == AnsweredBy::Phone
            && let Some(earlier) = listed
                .iter()
                .find(|earlier| earlier.answered_by == AnsweredBy::Phone)
        {
            return Err((
                number,
                format!(
                    "only one inbox is answered by phone, and '{}' is already",
                    earlier.name
                ),
            ));
        }
        listed.push(inbox);
    }

    Ok(listed)
}

fn parse_line(line: &str) -> Result<ListedInbox, String> {
    let columns: Vec<&str> = line.split('\t').map(str::trim).collect();
    let [name, _channel, answered_by, ..] = columns[..] else {
        return Err(
            "a line is the inbox's name, its channel and who answers it, separated by tabs"
                .to_owned(),
        );
    };
    if name.is_empty() {
        return Err("the inbox's name is empty".to_owned());
    }

    let words: Vec<&str> = answered_by.split_whitespace().collect();
    let answered_by = match words[..] {
        ["staff"] => AnsweredBy::Staff,
        ["phone"] => AnsweredBy::Phone,
        ["chat", model] => AnsweredBy::Chat {
            model: model.to_owned(),
        },
        _ => {
            return Err(format!(
                "who answers '{name}' is `staff`, `phone` or `chat <model>`, not `{answered_by}`"
            ));
        }
    };

    Ok(ListedInbox {
        name: name.to_owned(),
        answered_by,
    })
}

#[cfg(test)]
mod tests {
    use super::parse;
    use crate::{AnsweredBy, ListedInbox};

    fn listed(name: &str, answered_by: AnsweredBy) -> ListedInbox {
        ListedInbox {
            name: name.to_owned(),
            answered_by,
        }
    }

    #[test]
    fn comments_and_blank_lines_list_no_inbox() {
        let text = "# The company's inboxes.\n\n   \n# Phone\tapi\tphone\n";

        assert_eq!(parse(text), Ok(vec![]));
    }

    #[test]
    fn each_line_is_a_name_a_channel_and_who_answers_it() {
        let text = "Phone\tapi\tphone\n\
                    Website\twebsite\tchat guest\thttps://www.example.com\n\
                    Shop site\twebsite\tchat  shop-guest \thttps://shop.example.com\r\n\
                    WhatsApp\texisting\tstaff\n";

        assert_eq!(
            parse(text),
            Ok(vec![
                listed("Phone", AnsweredBy::Phone),
                listed(
                    "Website",
                    AnsweredBy::Chat {
                        model: "guest".to_owned()
                    }
                ),
                listed(
                    "Shop site",
                    AnsweredBy::Chat {
                        model: "shop-guest".to_owned()
                    }
                ),
                listed("WhatsApp", AnsweredBy::Staff),
            ])
        );
    }

    #[test]
    fn a_chat_with_no_model_names_its_line() {
        let text = "# inboxes\nWebsite\twebsite\tchat\thttps://www.example.com\n";

        let (line, reason) = parse(text).unwrap_err();

        assert_eq!(line, 2);
        assert!(reason.contains("chat <model>"), "{reason}");
    }

    #[test]
    fn a_line_without_who_answers_it_names_its_line() {
        let (line, _) = parse("Phone\tapi\n").unwrap_err();

        assert_eq!(line, 1);
    }

    #[test]
    fn a_name_listed_twice_is_refused() {
        let (line, reason) =
            parse("Website\twebsite\tstaff\thttps://a.example.com\nWebsite\tapi\tstaff\n")
                .unwrap_err();

        assert_eq!(line, 2);
        assert!(reason.contains("Website"), "{reason}");
    }

    #[test]
    fn a_second_inbox_answered_by_phone_is_refused() {
        let (line, _) = parse("Phone\tapi\tphone\nCalls\tapi\tphone\n").unwrap_err();

        assert_eq!(line, 2);
    }
}
