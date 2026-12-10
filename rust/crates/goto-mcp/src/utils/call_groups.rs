use chrono::{Datelike, TimeDelta, Timelike};
use chrono_tz::Tz;

use crate::stats::SummaryCall;
use crate::tools::{CallGroupBy, Direction, PhoneDirectory};

/// The rows a call counts in, each as an order and a name; rows sort by order, then by name.
/// `directory` names the company lines; without it a line is its number.
pub(crate) fn call_groups(
    call: &SummaryCall,
    by: CallGroupBy,
    zone: Tz,
    directory: Option<&PhoneDirectory>,
) -> Vec<(u32, String)> {
    let local = call.created.with_timezone(&zone);
    let named = |name: String| vec![(0, name)];
    match by {
        CallGroupBy::None => Vec::new(),
        CallGroupBy::Day => named(local.format("%Y-%m-%d").to_string()),
        CallGroupBy::Week => {
            let monday = local.date_naive()
                - TimeDelta::days(i64::from(local.weekday().num_days_from_monday()));
            named(monday.format("%Y-%m-%d").to_string())
        }
        CallGroupBy::Month => named(local.format("%Y-%m").to_string()),
        CallGroupBy::Weekday => vec![(
            local.weekday().num_days_from_monday(),
            local.format("%A").to_string(),
        )],
        CallGroupBy::Hour => vec![(local.hour(), format!("{:02}:00", local.hour()))],
        CallGroupBy::User if call.staff.is_empty() => named("no staff line".into()),
        CallGroupBy::User => call
            .staff
            .iter()
            .map(|line| (0, format!("{} ({})", line.name, line.extension)))
            .collect(),
        CallGroupBy::CompanyLine => named(match &call.company_number {
            Some(number) => directory
                .and_then(|directory| directory.company_line(number))
                .map_or_else(|| number.clone(), |line| line.label()),
            None => "no company line".into(),
        }),
        CallGroupBy::Direction => named(
            match call.direction {
                Direction::Inbound => "inbound",
                Direction::Outbound => "outbound",
            }
            .into(),
        ),
    }
}
