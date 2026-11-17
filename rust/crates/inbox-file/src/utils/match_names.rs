use chatwoot::models::Inbox;

use crate::{FoundInbox, FoundInboxes, InboxFileError, ListedInbox};

/// Gives each listed inbox the id of the Chatwoot inbox with exactly its name.
///
/// A name Chatwoot does not have, and a name more than one Chatwoot inbox has (either could be
/// meant), are left out and named, so the feature can run with the rest.
pub(crate) fn match_names(listed: &[&ListedInbox], chatwoot: &[Inbox]) -> FoundInboxes {
    let mut found = Vec::new();
    let mut missing = Vec::new();
    let mut same_name = Vec::new();

    for inbox in listed {
        let ids: Vec<u64> = chatwoot
            .iter()
            .filter(|known| known.name.as_deref() == Some(inbox.name.as_str()))
            .map(|known| known.id)
            .collect();
        match ids[..] {
            [] => missing.push(inbox.name.clone()),
            [id] => found.push(FoundInbox {
                id,
                name: inbox.name.clone(),
                answered_by: inbox.answered_by.clone(),
            }),
            _ => same_name.push(inbox.name.clone()),
        }
    }

    FoundInboxes {
        found,
        missing,
        same_name,
    }
}

/// For a feature that cannot work without its inboxes: a name more than one Chatwoot inbox has
/// stops it, and so does finding none of them.
pub(crate) fn refuse_unusable(found: FoundInboxes) -> Result<FoundInboxes, InboxFileError> {
    if !found.same_name.is_empty() {
        return Err(InboxFileError::SameName {
            names: found.same_name,
        });
    }

    if found.found.is_empty() && !found.missing.is_empty() {
        return Err(InboxFileError::NoneInChatwoot {
            names: found.missing,
        });
    }

    Ok(found)
}

#[cfg(test)]
mod tests {
    use chatwoot::models::Inbox;

    use super::{match_names, refuse_unusable};
    use crate::{AnsweredBy, FoundInbox, FoundInboxes, InboxFileError, ListedInbox};

    fn chatwoot_inbox(id: u64, name: &str) -> Inbox {
        Inbox {
            id,
            name: Some(name.to_owned()),
            ..Inbox::default()
        }
    }

    fn listed(name: &str, answered_by: AnsweredBy) -> ListedInbox {
        ListedInbox {
            name: name.to_owned(),
            answered_by,
        }
    }

    fn guest() -> AnsweredBy {
        AnsweredBy::Chat {
            model: "guest".to_owned(),
        }
    }

    #[test]
    fn each_name_gets_the_id_of_its_chatwoot_inbox_and_the_others_are_named() {
        let website = listed("Website", guest());
        let whatsapp = listed("WhatsApp", AnsweredBy::Staff);
        let shop = listed("Shop", AnsweredBy::Staff);
        let chatwoot = [
            chatwoot_inbox(3, "Shop"),
            chatwoot_inbox(4, "Website"),
            chatwoot_inbox(9, "Shop"),
        ];

        let found = match_names(&[&website, &whatsapp, &shop], &chatwoot);

        assert_eq!(
            found,
            FoundInboxes {
                found: vec![FoundInbox {
                    id: 4,
                    name: "Website".to_owned(),
                    answered_by: guest(),
                }],
                missing: vec!["WhatsApp".to_owned()],
                same_name: vec!["Shop".to_owned()],
            }
        );
    }

    #[test]
    fn a_name_that_two_chatwoot_inboxes_have_is_refused() {
        let website = listed("Website", guest());
        let chatwoot = [chatwoot_inbox(4, "Website"), chatwoot_inbox(9, "Website")];

        let error = refuse_unusable(match_names(&[&website], &chatwoot)).unwrap_err();

        assert!(
            matches!(&error, InboxFileError::SameName { names } if names == &["Website"]),
            "{error}"
        );
    }

    #[test]
    fn none_found_is_refused_with_their_names() {
        let phone = listed("Phone", AnsweredBy::Phone);

        let error =
            refuse_unusable(match_names(&[&phone], &[chatwoot_inbox(4, "Website")])).unwrap_err();

        assert!(
            matches!(&error, InboxFileError::NoneInChatwoot { names } if names == &["Phone"]),
            "{error}"
        );
    }
}
