use std::sync::{Arc, Mutex, PoisonError};

use crate::{FeatureStatus, Health};

/// The line `/health` shows beside a running feature. The feature may change it while it runs,
/// such as when something it looks up at each pass answers again. It holds variable names and
/// error text, never a secret value.
#[derive(Debug, Clone, Default)]
pub struct FeatureNote(Arc<Mutex<Shown>>);

#[derive(Debug, Default)]
struct Shown {
    note: Option<String>,
    board: Option<(Health, &'static str)>,
}

impl FeatureNote {
    pub fn new(note: Option<String>) -> Self {
        Self(Arc::new(Mutex::new(Shown { note, board: None })))
    }

    pub fn get(&self) -> Option<String> {
        self.shown().note.clone()
    }

    pub fn set(&self, note: Option<String>) {
        let mut shown = self.shown();
        shown.note = note;
        if let Some((health, feature)) = &shown.board {
            health.set_feature(
                feature,
                FeatureStatus::running_with_note(shown.note.clone()),
            );
        }
    }

    /// Shows the note on the board from now on, as the feature `feature` that is running.
    pub(crate) fn show_on(&self, health: Health, feature: &'static str) {
        let mut shown = self.shown();
        health.set_feature(
            feature,
            FeatureStatus::running_with_note(shown.note.clone()),
        );
        shown.board = Some((health, feature));
    }

    // A panic while the note is held cannot leave it half written: every write is one assignment.
    fn shown(&self) -> std::sync::MutexGuard<'_, Shown> {
        self.0.lock().unwrap_or_else(PoisonError::into_inner)
    }
}

#[cfg(test)]
mod tests {
    use super::FeatureNote;
    use crate::{FeatureStatus, Health};

    #[test]
    fn a_note_changed_while_the_feature_runs_is_what_health_shows() {
        let health = Health::default();
        let note = FeatureNote::new(Some("Chatwoot did not answer".into()));

        note.show_on(health.clone(), "desk");
        let at_start = health.report().features["desk"].clone();
        note.set(None);
        let later = health.report().features["desk"].clone();

        assert_eq!(
            at_start,
            FeatureStatus::running_with_note(Some("Chatwoot did not answer".into()))
        );
        assert_eq!(later, FeatureStatus::running());
    }
}
