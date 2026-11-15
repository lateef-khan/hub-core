use std::time::Duration;

use chatwoot::models::{Inbox, OfficeHours};
use chatwoot::office_hours;
use tokio::time::Instant;

use crate::app::App;

/// An hours inbox that was read less than this long ago is not read again.
const LIFETIME: Duration = Duration::from_secs(300);

impl<A> App<A> {
    /// Whether the office is open now, by the working hours of the hours inbox. With no hours inbox
    /// set, the office is always open.
    pub(crate) async fn office_hours(&self) -> Result<OfficeHours, chatwoot::Error> {
        let now = (self.clock)();
        let Some(inbox_id) = self.options.phone.chatwoot.hours_inbox else {
            return Ok(office_hours(&Inbox::default(), now));
        };
        let mut read = self.hours.lock().await;
        if read.as_ref().is_none_or(|(at, _)| at.elapsed() > LIFETIME) {
            *read = Some((Instant::now(), self.chatwoot.inboxes().get(inbox_id).await?));
        }
        let (_, inbox) = read.as_ref().expect("the inbox was just read");
        let hours = office_hours(inbox, now);
        drop(read);
        Ok(hours)
    }
}
