use std::collections::{HashSet, VecDeque};

/// The ids of the messages already taken, so a webhook sent twice is answered once. It keeps
/// the latest few thousand; a repeat comes within seconds.
#[derive(Debug)]
pub struct SeenMessages {
    ids: HashSet<u64>,
    order: VecDeque<u64>,
    capacity: usize,
}

impl SeenMessages {
    pub fn new(capacity: usize) -> Self {
        Self {
            ids: HashSet::new(),
            order: VecDeque::new(),
            capacity,
        }
    }

    /// True the first time an id comes, false after.
    pub fn first_time(&mut self, id: u64) -> bool {
        if !self.ids.insert(id) {
            return false;
        }
        self.order.push_back(id);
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
    use super::SeenMessages;

    #[test]
    fn an_id_is_new_once() {
        let mut seen = SeenMessages::new(10);

        assert!(seen.first_time(7));
        assert!(!seen.first_time(7));
        assert!(seen.first_time(8));
    }

    #[test]
    fn the_oldest_id_is_forgotten_when_the_memory_is_full() {
        let mut seen = SeenMessages::new(2);
        seen.first_time(1);
        seen.first_time(2);
        seen.first_time(3);

        assert!(seen.first_time(1));
        assert!(!seen.first_time(3));
    }
}
