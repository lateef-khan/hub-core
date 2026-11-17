use chatwoot::models::Inbox;

use crate::{FoundInbox, FoundInboxes, InboxFileError, ListedInbox};

/// Gives each listed inbox the id of the Chatwoot inbox with exactly its name.
///
/// A name Chatwoot does not have is left out and named, so the feature runs with the rest; with
/// none found it is an error, as the feature has nothing to work with. Two Chatwoot inboxes with
/// one name is an error: either could be meant.
pub(crate) fn match_names(
    listed: &[&ListedInbox],
    chatwoot: &[Inbox],
) -> Result<FoundInboxes, InboxFileError> {
    let mut found = Vec::new();
    let mut missing = Vec::new();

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
            _ => {
                return Err(InboxFileError::SameName {
                    name: inbox.name.clone(),
                    ids,
                });
            }
        }
    }

    if found.is_empty() && !missing.is_empty() {
        return Err(InboxFileError::NoneInChatwoot { names: missing });
    }

    Ok(FoundInboxes { found, missing })
}

#[cfg(test)]
mod tests {
    use chatwoot::models::Inbox;

    use super::match_names;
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
        let chatwoot = [chatwoot_inbox(3, "Phone"), chatwoot_inbox(4, "Website")];

        let found = match_names(&[&website, &whatsapp], &chatwoot).unwrap();

        assert_eq!(
            found,
            FoundInboxes {
                found: vec![FoundInbox {
                    id: 4,
                    name: "Website".to_owned(),
                    answered_by: guest(),
                }],
                missing: vec!["WhatsApp".to_owned()],
            }
        );
    }

    #[test]
    fn a_name_that_two_chatwoot_inboxes_have_is_refused() {
        let website = listed("Website", guest());
        let chatwoot = [chatwoot_inbox(4, "Website"), chatwoot_inbox(9, "Website")];

        let error = match_names(&[&website], &chatwoot).unwrap_err();

        assert!(
            matches!(&error, InboxFileError::SameName { name, ids } if name == "Website" && ids == &[4, 9]),
            "{error}"
        );
    }

    #[test]
    fn none_found_is_an_error_that_names_them() {
        let phone = listed("Phone", AnsweredBy::Phone);

        let error = match_names(&[&phone], &[chatwoot_inbox(4, "Website")]).unwrap_err();

        assert!(
            matches!(&error, InboxFileError::NoneInChatwoot { names } if names == &["Phone"]),
            "{error}"
        );
    }
}
