use std::collections::{HashMap, VecDeque};

/// A line of jobs per conversation. A conversation has a line while a worker serves it, so
/// pushing tells whether to start one.
#[derive(Debug)]
pub struct Queues<J> {
    lines: HashMap<u64, VecDeque<J>>,
}

impl<J> Queues<J> {
    pub fn new(lines: HashMap<u64, VecDeque<J>>) -> Self {
        Self { lines }
    }

    /// Puts the job last in the conversation's line. True when the conversation had no line, so
    /// the caller must start its worker.
    pub fn push(&mut self, conversation: u64, job: J) -> bool {
        match self.lines.get_mut(&conversation) {
            Some(line) => {
                line.push_back(job);
                false
            }
            None => {
                self.lines.insert(conversation, VecDeque::from([job]));
                true
            }
        }
    }

    /// The first job of the line. When none is left the line is closed, and the worker stops.
    pub fn next(&mut self, conversation: u64) -> Option<J> {
        let job = self.lines.get_mut(&conversation)?.pop_front();
        if job.is_none() {
            self.lines.remove(&conversation);
        }
        job
    }
}

#[cfg(test)]
mod tests {
    use super::Queues;

    #[test]
    fn jobs_of_one_conversation_come_out_in_the_order_they_went_in() {
        let mut queues = Queues::new(Default::default());

        assert!(queues.push(24, "first"));
        assert!(!queues.push(24, "second"));

        assert_eq!(queues.next(24), Some("first"));
        assert_eq!(queues.next(24), Some("second"));
        assert_eq!(queues.next(24), None);
    }

    #[test]
    fn a_closed_line_starts_a_new_worker_and_other_conversations_have_their_own() {
        let mut queues = Queues::new(Default::default());
        queues.push(24, "a");
        assert!(queues.push(31, "b"));
        queues.next(24);
        queues.next(24);

        assert!(queues.push(24, "c"));
        assert_eq!(queues.next(31), Some("b"));
    }
}
