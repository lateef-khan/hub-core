use std::collections::{HashSet, VecDeque};

/// The ids of the calls already taken, so a webhook sent twice starts one call. OpenAI sends
/// an event again until it gets an answer; a repeat comes within seconds, so the latest few
/// hundred calls are enough.
#[derive(Debug)]
pub struct SeenCalls {
    ids: HashSet<String>,
    order: VecDeque<String>,
    capacity: usize,
}

impl SeenCalls {
    pub fn new(capacity: usize) -> Self {
        Self {
            ids: HashSet::new(),
            order: VecDeque::new(),
            capacity,
        }
    }

    /// True the first time an id comes, false after.
    pub fn first_time(&mut self, id: &str) -> bool {
        if !self.ids.insert(id.to_owned()) {
            return false;
        }
        self.order.push_back(id.to_owned());
        if self.order.len() > self.capacity
            && let Some(oldest) = self.order.pop_front()
        {
            self.ids.remove(&oldest);
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::SeenCalls;

    #[test]
    fn a_call_is_new_once() {
        let mut seen = SeenCalls::new(10);

        assert!(seen.first_time("call_a"));
        assert!(!seen.first_time("call_a"));
        assert!(seen.first_time("call_b"));
    }

    #[test]
    fn the_oldest_call_is_forgotten_when_the_memory_is_full() {
        let mut seen = SeenCalls::new(2);
        seen.first_time("call_a");
        seen.first_time("call_b");
        seen.first_time("call_c");

        assert!(seen.first_time("call_a"));
        assert!(!seen.first_time("call_c"));
    }
}
