use std::time::Duration;

use crate::models::ChatSummary;

/// The chats last touched more than `idle` before `now` (seconds since the epoch).
pub(crate) fn idle_chats(chats: Vec<ChatSummary>, now: u64, idle: Duration) -> Vec<ChatSummary> {
    let cutoff = now.saturating_sub(idle.as_secs());
    chats
        .into_iter()
        .filter(|chat| chat.updated_at < cutoff)
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn chat(id: &str, updated_at: u64) -> ChatSummary {
        ChatSummary {
            id: id.into(),
            title: format!("chatwoot:{id}"),
            updated_at,
        }
    }

    // The sweep deleted a chat idle for 2 minutes in the experiment; one touched within the
    // idle time stays, and so does one touched exactly `idle` ago.
    #[test]
    fn only_chats_idle_longer_than_the_limit_are_picked() {
        let now = 10_000;
        let chats = vec![
            chat("old", 9_000),
            chat("edge", 9_400),
            chat("fresh", 9_900),
        ];

        let picked = idle_chats(chats, now, Duration::from_secs(600));

        assert_eq!(picked, vec![chat("old", 9_000)]);
    }
}
