use super::{PhoneFile, TransferLine, TransferMode};

const INBOXES: &str = "chatwoot:\n  phone_inbox: 2\n  hours_inbox: 1\n";

fn file(rest: &str) -> PhoneFile {
    PhoneFile::parse(&format!("{INBOXES}{rest}")).unwrap()
}

fn line(department: &str, extension: &str) -> Option<TransferLine> {
    Some(TransferLine {
        department: department.into(),
        extension: extension.into(),
    })
}

const DEPARTMENTS: &str = "transfer:\n  mode: goto\ndepartments:\n  sales: '1101'\n  service: \"1102\"\n  operator: '1107'\n";

#[test]
fn the_inboxes_are_read_and_the_idle_time_defaults_to_an_hour() {
    let file = file("transfer:\n  mode: goto\n");

    assert_eq!(file.chatwoot.phone_inbox, 2);
    assert_eq!(file.chatwoot.hours_inbox, 1);
    assert_eq!(file.call_chat_idle_minutes, 60);
}

#[test]
fn the_idle_time_can_be_set() {
    let file = PhoneFile::parse(
        "chatwoot: { phone_inbox: 2, hours_inbox: 1 }\ntransfer: { mode: goto }\ncall_chat_idle_minutes: 30\n",
    )
    .unwrap();

    assert_eq!(file.call_chat_idle_minutes, 30);
}

#[test]
fn a_missing_inbox_is_an_error_that_names_it() {
    let error =
        PhoneFile::parse("chatwoot:\n  phone_inbox: 2\ntransfer: { mode: goto }\n").unwrap_err();

    assert!(error.contains("hours_inbox"), "{error}");
}

#[test]
fn both_transfer_modes_are_read() {
    assert_eq!(
        file("transfer: { mode: goto }").transfer.mode,
        TransferMode::Goto
    );
    assert_eq!(
        file("transfer: { mode: sip-refer, test_target: '8610' }")
            .transfer
            .mode,
        TransferMode::SipRefer
    );
}

#[test]
fn the_bridge_host_of_a_refer_is_optional() {
    assert_eq!(
        file("transfer: { mode: sip-refer }").transfer.refer_host,
        None
    );
    assert_eq!(
        file("transfer: { mode: sip-refer, refer_host: pbx.example }")
            .transfer
            .refer_host
            .as_deref(),
        Some("pbx.example")
    );
}

#[test]
fn an_unknown_transfer_mode_is_an_error() {
    let error =
        PhoneFile::parse(&format!("{INBOXES}transfer: {{ mode: carrier-pigeon }}\n")).unwrap_err();

    assert!(error.contains("carrier-pigeon"), "{error}");
}

#[test]
fn the_department_is_the_listed_one_spelled_as_the_list_has_it_else_the_operator() {
    let file = file(DEPARTMENTS);

    for (asked, department) in [
        (Some("sales"), "sales"),
        (Some("SALES"), "sales"),
        (Some("warranty"), "operator"),
        (None, "operator"),
    ] {
        assert_eq!(file.department_for(asked), department, "{asked:?}");
    }
}

#[test]
fn a_department_goes_to_its_extension() {
    let file = file(DEPARTMENTS);

    assert_eq!(file.transfer_line(Some("service")), line("service", "1102"));
    assert_eq!(
        file.transfer_line(Some("warranty")),
        line("operator", "1107")
    );
}

#[test]
fn a_department_that_is_no_extension_has_no_line() {
    for extension in ["11 01", "ext-1101", ""] {
        let file = file(&format!(
            "transfer: {{ mode: goto }}\ndepartments:\n  sales: '{extension}'\n"
        ));

        assert_eq!(file.transfer_line(Some("sales")), None, "{extension:?}");
    }
}

#[test]
fn no_departments_means_no_line() {
    assert_eq!(
        file("transfer: { mode: goto }").transfer_line(Some("sales")),
        None
    );
}

#[test]
fn a_test_target_takes_every_transfer_and_is_a_tel_uri_or_bare_digits() {
    for target in ["8610", " tel:8610 ", "sip:8610@pbx.example"] {
        let file = file(&format!(
            "transfer: {{ mode: goto, test_target: '{target}' }}\ndepartments:\n  sales: '1101'\n"
        ));

        assert_eq!(
            file.transfer_line(Some("sales")),
            line("sales", "8610"),
            "{target:?}"
        );
    }
}

#[test]
fn a_test_target_that_holds_no_digits_has_no_line() {
    let file = file(
        "transfer: { mode: goto, test_target: 'sip:desk@pbx.example' }\ndepartments:\n  sales: '1101'\n",
    );

    assert_eq!(file.transfer_line(Some("sales")), None);
}
