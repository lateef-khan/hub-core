//! The caller's newest handoff note, for a company's Open WebUI Filter. The Filter runs inside Open
//! WebUI, where any administrator can read what the container holds, so it asks this private door
//! instead of holding a Chatwoot token. This door is for the private network only.

mod handoff_note_answer;
mod handoff_note_request;
mod utils;

use std::time::Duration;

use axum::extract::State;
use axum::http::StatusCode;
use axum::routing::post;
use axum::{Json, Router};
use chatwoot::{ChatwootClient, Error};
use tokio::time::timeout;

pub use handoff_note_answer::HandoffNoteAnswer;
pub use handoff_note_request::HandoffNoteRequest;
use utils::newest_handoff::newest_handoff;

/// The Filter waits on this answer in the caller's first turn, so Chatwoot gets only this long.
const CHATWOOT_WAIT: Duration = Duration::from_secs(3);

#[derive(Clone)]
struct Lookup {
    chatwoot: ChatwootClient,
    inbox: u64,
}

/// `POST /handoff-note`, read-only. `chatwoot` is the administrator's client, which finds the
/// contact; `inbox` is the phone inbox, where the calls are written.
pub fn router(chatwoot: ChatwootClient, inbox: u64) -> Router {
    Router::new()
        .route("/handoff-note", post(handoff_note))
        .with_state(Lookup { chatwoot, inbox })
}

async fn handoff_note(
    State(lookup): State<Lookup>,
    Json(request): Json<HandoffNoteRequest>,
) -> Result<Json<HandoffNoteAnswer>, StatusCode> {
    let found = timeout(
        CHATWOOT_WAIT,
        find(&lookup.chatwoot, lookup.inbox, &request.caller_number),
    )
    .await;
    match found {
        Ok(Ok(note)) => Ok(Json(HandoffNoteAnswer { note })),
        Ok(Err(error)) => {
            tracing::warn!(%error, "no handoff note: Chatwoot could not be read");
            Err(StatusCode::BAD_GATEWAY)
        }
        Err(_) => {
            tracing::warn!("no handoff note: Chatwoot took too long");
            Err(StatusCode::GATEWAY_TIMEOUT)
        }
    }
}

/// The newest private handoff note on the caller's conversation in the phone inbox. None for a
/// caller staff do not know and for a conversation with no handoff note. Only the newest page of
/// messages is read: a note older than a page is history.
async fn find(
    chatwoot: &ChatwootClient,
    inbox: u64,
    number: &str,
) -> Result<Option<String>, Error> {
    let Some(contact) = chatwoot
        .contacts()
        .search(number)
        .await?
        .into_iter()
        .find(|contact| contact.phone_number.as_deref() == Some(number))
    else {
        return Ok(None);
    };

    let Some(conversation) = chatwoot
        .contacts()
        .conversations(contact.id)
        .await?
        .into_iter()
        .find(|conversation| conversation.inbox_id == inbox)
    else {
        return Ok(None);
    };

    let page = chatwoot
        .conversations()
        .messages(conversation.id, None)
        .await?;

    Ok(newest_handoff(&page).map(str::to_owned))
}
