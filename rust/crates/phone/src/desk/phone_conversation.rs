use chatwoot::models::{Contact, ConversationStatus, NewContact, NewConversation};
use chatwoot::{ChatwootClient, Error};

/// The caller's conversation in the phone inbox: their open one, else a new pending one. The
/// contact is the one with this exact number, else a new one.
///
/// A new conversation is asked for with the contact's own key in the inbox, when there is one.
/// An inbox set to reopen the same conversation then gives back the caller's earlier one, even
/// a resolved one, and the caller's first line reopens it. A second key would hide it.
pub async fn find_or_make(
    chatwoot: &ChatwootClient,
    inbox: u64,
    number: &str,
) -> Result<u64, Error> {
    let contact = match find_contact(chatwoot, number).await? {
        Some(contact) => contact,
        None => make_contact(chatwoot, inbox, number).await?,
    };

    let theirs = chatwoot.contacts().conversations(contact.id).await?;
    if let Some(open) = theirs.iter().find(|conversation| {
        conversation.inbox_id == inbox && conversation.status != ConversationStatus::Resolved
    }) {
        return Ok(open.id);
    }

    let source_id = match key_in(&contact, inbox) {
        Some(source_id) => source_id,
        None => {
            chatwoot
                .contacts()
                .add_inbox(contact.id, inbox)
                .await?
                .source_id
        }
    };
    let made = chatwoot
        .conversations()
        .create(&NewConversation {
            source_id,
            inbox_id: inbox,
            contact_id: Some(contact.id),
            status: Some(ConversationStatus::Pending),
        })
        .await?;
    Ok(made.id)
}

/// The contact's key in the inbox, if it has one.
fn key_in(contact: &Contact, inbox: u64) -> Option<String> {
    contact
        .contact_inboxes
        .iter()
        .find(|place| place.inbox.as_ref().is_some_and(|known| known.id == inbox))
        .map(|place| place.source_id.clone())
}

/// Chatwoot's search matches part of a number, so only the exact one counts.
async fn find_contact(chatwoot: &ChatwootClient, number: &str) -> Result<Option<Contact>, Error> {
    Ok(chatwoot
        .contacts()
        .search(number)
        .await?
        .into_iter()
        .find(|contact| contact.phone_number.as_deref() == Some(number)))
}

/// Two calls from one number at the same moment both find no contact, and the second create is
/// refused because the number is taken. That second call uses the contact the first made.
async fn make_contact(
    chatwoot: &ChatwootClient,
    inbox: u64,
    number: &str,
) -> Result<Contact, Error> {
    let created = chatwoot
        .contacts()
        .create(&NewContact {
            name: number.to_owned(),
            phone_number: Some(number.to_owned()),
            inbox_id: Some(inbox),
            ..NewContact::default()
        })
        .await;
    match created {
        Err(Error::Api { status: 422, .. }) => {
            find_contact(chatwoot, number).await?.ok_or(Error::Api {
                status: 422,
                body: "the number is taken, and no contact has it".into(),
            })
        }
        other => other,
    }
}
