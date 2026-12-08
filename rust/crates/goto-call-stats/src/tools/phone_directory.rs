use schemars::JsonSchema;
use serde::Serialize;

use super::{CompanyLine, QueueLine, StaffLine};

/// The names the other tools take: staff lines, company numbers and call queues.
#[derive(Debug, Clone, Default, Serialize, JsonSchema)]
pub struct PhoneDirectory {
    pub users: Vec<StaffLine>,
    pub company_lines: Vec<CompanyLine>,
    pub queues: Vec<QueueLine>,
    pub notes: Vec<String>,
}

impl PhoneDirectory {
    /// The company line with this number.
    pub fn company_line(&self, number: &str) -> Option<&CompanyLine> {
        self.company_lines.iter().find(|line| line.number == number)
    }
}
