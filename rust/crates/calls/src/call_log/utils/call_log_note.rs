//! The private note one call gets in Chatwoot.

use chrono::TimeDelta;
use chrono_tz::Tz;
use goto::models::{CallReport, OutsideParty, ReportStaff};

use crate::utils::display_phone;

/// Whether a call gets a note: one with a party outside that reached a staff phone.
pub fn is_worth_logging(report: &CallReport) -> bool {
    report.outside.is_some()
        && report
            .staff
            .iter()
            .any(|staff| staff.first_ringing.is_some() || staff.first_connected.is_some())
}

/// The `source_id` a call's note carries.
pub fn source_id(call_id: &str) -> String {
    format!("goto:{call_id}")
}

/// The note's last line, which names the call in GoTo.
pub fn marker(call_id: &str) -> String {
    format!("GoTo call {call_id}")
}

/// Writes the note, one fact per line. `zone` is the time zone the time is shown in.
pub fn write(report: &CallReport, brand: Option<&str>, zone: Tz) -> String {
    let mut lines = vec![header(report), line_of(report, brand)];
    if let (false, Some(caller)) = (report.outbound, &report.outside) {
        lines.push(caller_id(caller));
    }
    lines.push(times(report, zone));
    lines.push(marker(&report.id));
    lines.join("\n")
}

fn header(report: &CallReport) -> String {
    if report.outbound {
        outbound_header(report)
    } else {
        inbound_header(report)
    }
}

fn outbound_header(report: &CallReport) -> String {
    // With no times at all, the first one GoTo lists is the best guess; none listed, no one is named.
    let caller = report
        .staff
        .iter()
        .filter(|staff| staff.first_ringing.is_some() || staff.first_connected.is_some())
        .min_by_key(|staff| staff.first_ringing.or(staff.first_connected))
        .or(report.staff.first());
    let outcome = if report
        .outside
        .as_ref()
        .is_some_and(|outside| outside.first_connected.is_some())
    {
        "Answered"
    } else {
        "No answer"
    };
    match caller {
        Some(caller) => format!("📞 Outbound call by {} · {outcome}", who(caller)),
        None => format!("📞 Outbound call · {outcome}"),
    }
}

fn inbound_header(report: &CallReport) -> String {
    let mut answered: Vec<&ReportStaff> = report
        .staff
        .iter()
        .filter(|staff| staff.first_connected.is_some())
        .collect();
    answered.sort_by_key(|staff| staff.first_connected);

    if !answered.is_empty() {
        let names: Vec<String> = answered.into_iter().map(who).collect();
        let voicemail = if report.voicemail {
            " · then voicemail"
        } else {
            ""
        };
        return format!(
            "📞 Inbound call · Answered by {}{voicemail}",
            names.join(", then ")
        );
    }

    let mut rang: Vec<&ReportStaff> = report
        .staff
        .iter()
        .filter(|staff| staff.first_ringing.is_some())
        .collect();
    rang.sort_by_key(|staff| staff.first_ringing);
    let rang: Vec<String> = rang.into_iter().map(who).collect();
    let outcome = if report.voicemail {
        "Voicemail"
    } else if report.queue_abandoned {
        "Caller hung up in queue"
    } else {
        "Missed"
    };
    if rang.is_empty() {
        format!("📞 Inbound call · {outcome}")
    } else {
        format!("📞 Inbound call · {outcome} · rang {}", rang.join(", "))
    }
}

fn line_of(report: &CallReport, brand: Option<&str>) -> String {
    let number = report.company_line.as_deref().map(display_phone);
    let line = [brand.map(str::to_owned), number]
        .into_iter()
        .flatten()
        .collect::<Vec<_>>()
        .join(" ");
    match &report.queue_name {
        Some(queue) => format!("Line: {line} → {queue}"),
        None => format!("Line: {line}"),
    }
}

fn caller_id(caller: &OutsideParty) -> String {
    // GoTo pads caller-id names with runs of spaces, such as "GRAND PR     TX".
    let name = caller
        .caller_id_name
        .as_deref()
        .unwrap_or_default()
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ");
    let number = display_phone(&caller.number);
    if name.is_empty() {
        format!("Caller ID: {number}")
    } else {
        format!("Caller ID: {name}, {number}")
    }
}

fn times(report: &CallReport, zone: Tz) -> String {
    let started = report.created.with_timezone(&zone);
    let when = started.format("%a %b %-d, %Y, %-I:%M %p %Z").to_string();

    let connected = if report.outbound {
        report
            .outside
            .as_ref()
            .and_then(|outside| outside.first_connected)
    } else {
        report
            .staff
            .iter()
            .filter_map(|staff| staff.first_connected)
            .min()
    };
    let Some(connected) = connected else {
        return when;
    };

    let talked = format!("talked {}", duration(report.ended - connected));
    if report.outbound {
        format!("{when} · {talked}")
    } else {
        format!(
            "{when} · waited {} · {talked}",
            duration(connected - report.created)
        )
    }
}

fn who(staff: &ReportStaff) -> String {
    format!("{} ({})", staff.name, staff.extension)
}

/// `6:14`, or `1:02:05` from one hour on. Hours are the total, so a day and an hour is `25`.
fn duration(span: TimeDelta) -> String {
    let seconds = span.num_seconds().max(0);
    let (hours, minutes, rest) = (seconds / 3600, seconds / 60 % 60, seconds % 60);
    if hours >= 1 {
        format!("{hours}:{minutes:02}:{rest:02}")
    } else {
        format!("{}:{rest:02}", seconds / 60)
    }
}

#[cfg(test)]
mod tests;
