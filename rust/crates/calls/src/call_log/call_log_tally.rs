use std::collections::HashMap;

use super::CallLogResult;

/// How many calls the worker copied, found copied already, skipped, found not ready, and failed on.
#[derive(Debug, Default)]
pub struct CallLogTally {
    results: HashMap<CallLogResult, usize>,
    failed: usize,
    processed: usize,
}

impl CallLogTally {
    pub fn processed(&self) -> usize {
        self.processed
    }

    /// Counts one call: what its copy did, or `None` when it failed.
    pub fn add(&mut self, result: Option<CallLogResult>) {
        self.processed += 1;
        match result {
            Some(done) => *self.results.entry(done).or_default() += 1,
            None => self.failed += 1,
        }
    }

    /// The counts as the worker's log lines name them.
    pub fn summary(&self) -> String {
        let count = |result| self.results.get(&result).copied().unwrap_or_default();
        format!(
            "{} processed ({} copied, {} already copied, {} skipped, {} not ready, {} failed)",
            self.processed,
            count(CallLogResult::Copied),
            count(CallLogResult::AlreadyCopied),
            count(CallLogResult::Skipped),
            count(CallLogResult::NotReady),
            self.failed,
        )
    }
}
