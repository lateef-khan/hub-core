use goto::models::{Notification, NotificationContent};

/// The call a report notification is about: its report is ready to read. Call events share the
/// webhook, so any other notification gives `None`.
pub fn report_call_id(notification: &Notification) -> Option<&str> {
    match &notification.content {
        NotificationContent::ReportSummary(report) => Some(&report.conversation_space_id),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use std::path::Path;

    use goto::models::Notification;

    use super::report_call_id;

    #[test]
    fn report_event_names_its_call() {
        let file = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("../goto/tests/fixtures/report_summary_event.json");
        let notification: Notification =
            serde_json::from_str(&std::fs::read_to_string(file).unwrap()).unwrap();

        assert_eq!(
            report_call_id(&notification),
            Some("84dcee04-ba4d-33c5-b00b-c0e57599fa69")
        );
    }
}
