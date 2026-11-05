use super::{Call, State};
use crate::live::AppendKind;

impl Call {
    /// Gives the voice a plan as a thinking note, which it may speak; the newest plan replaces the
    /// others. A plan that comes while a question waits for its answer is sent after the answer.
    pub(crate) fn plan(&self, text: &str) {
        let mut state = self.state();
        self.send_plan(&mut state, text);
    }

    /// Gives the voice the warm-up's plan, unless the voice has already handed a question over:
    /// the plan was made for the start of the call, and the question's own answer ends with a
    /// fresher one. Says whether the plan was given.
    pub(super) fn warm_up_plan(&self, text: &str) -> bool {
        let mut state = self.state();
        let give = !state.asked_backend;
        if give {
            self.send_plan(&mut state, text);
        }
        drop(state);

        give
    }

    fn send_plan(&self, state: &mut State, text: &str) {
        let asks_open = state.open_asks > 0;
        let note = state.plans.plan(text, asks_open);
        tracing::info!(
            call = self.key,
            plan = state.plans.count(),
            held = note.is_none(),
            text,
            "plan"
        );
        // Sent under the lock, so an answer that ends now cannot slip in between.
        if let Some(note) = note {
            self.out.append(AppendKind::Thinking, None, &note);
        }
    }

    /// Closes a question to the backend and sends the plan held for its answer, unless another
    /// question is still open.
    pub(super) fn close_ask(&self) {
        let mut state = self.state();
        state.open_asks -= 1;
        let asks_open = state.open_asks > 0;
        if let Some(note) = state.plans.release(asks_open) {
            tracing::info!(call = self.key, "the held plan is sent after the answer");
            self.out.append(AppendKind::Thinking, None, &note);
        }
    }
}
