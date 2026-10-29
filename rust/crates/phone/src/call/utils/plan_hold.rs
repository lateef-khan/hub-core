/// The voice speaks a plan that lands while a question to the backend waits for its answer, before
/// that answer. So a plan that comes then is held and sent right after the answer.
#[derive(Debug, Default)]
pub struct PlanHold {
    count: usize,
    held: Option<String>,
}

impl PlanHold {
    /// Numbers a new plan and gives the note to send now, or none when a question is open and
    /// the note is held. A newer held plan replaces an older one.
    pub fn plan(&mut self, text: &str, asks_open: bool) -> Option<String> {
        self.count += 1;
        let note = format!(
            "Plan {}. This replaces every earlier plan.\n{text}",
            self.count
        );
        if asks_open {
            self.held = Some(note);
            None
        } else {
            Some(note)
        }
    }

    /// The held note, once no question is open.
    pub fn release(&mut self, asks_open: bool) -> Option<String> {
        if asks_open { None } else { self.held.take() }
    }

    pub fn count(&self) -> usize {
        self.count
    }
}

#[cfg(test)]
mod tests {
    use super::PlanHold;

    #[test]
    fn a_plan_with_no_open_question_is_sent_at_once() {
        let mut plans = PlanHold::default();

        assert_eq!(
            plans.plan("Ask which year.", false).as_deref(),
            Some("Plan 1. This replaces every earlier plan.\nAsk which year.")
        );
        assert_eq!(plans.release(false), None);
    }

    #[test]
    fn a_plan_during_a_question_waits_for_the_answer() {
        let mut plans = PlanHold::default();

        assert_eq!(plans.plan("Ask which year.", true), None);
        assert_eq!(
            plans.release(false).as_deref(),
            Some("Plan 1. This replaces every earlier plan.\nAsk which year.")
        );
        assert_eq!(plans.release(false), None);
    }

    #[test]
    fn only_the_newest_held_plan_is_sent() {
        let mut plans = PlanHold::default();

        plans.plan("Ask which year.", true);
        plans.plan("Ask for the serial number.", true);

        assert_eq!(
            plans.release(false).as_deref(),
            Some("Plan 2. This replaces every earlier plan.\nAsk for the serial number.")
        );
    }

    #[test]
    fn a_held_plan_waits_while_another_question_is_open() {
        let mut plans = PlanHold::default();

        plans.plan("Ask which year.", true);

        assert_eq!(plans.release(true), None);
        assert_eq!(
            plans.release(false).as_deref(),
            Some("Plan 1. This replaces every earlier plan.\nAsk which year.")
        );
    }
}
