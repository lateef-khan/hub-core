use super::{PhoneFile, TransferLine, TransferMode, TransferRefusal};

const INBOXES: &str = "chatwoot:\n  phone_inbox: 2\n  hours_inbox: 1\n";

fn file(rest: &str) -> PhoneFile {
    PhoneFile::parse(&format!("{INBOXES}{rest}")).unwrap()
}

fn line(department: &str, extension: &str) -> TransferLine {
    TransferLine {
        department: department.into(),
        extension: extension.into(),
    }
}

const DEPARTMENTS: &str = "transfer:\n  mode: goto\ndepartments:\n  sales: '1101'\n  service: \"1102\"\n  operator: '1107'\n";

#[test]
fn the_inboxes_are_read_and_the_idle_time_defaults_to_an_hour() {
    let file = file("transfer:\n  mode: goto\n");

    assert_eq!(file.chatwoot.phone_inbox, 2);
    assert_eq!(file.chatwoot.hours_inbox, Some(1));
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
fn a_missing_phone_inbox_is_an_error_that_names_it() {
    let error =
        PhoneFile::parse("chatwoot:\n  hours_inbox: 1\ntransfer: { mode: goto }\n").unwrap_err();

    assert!(error.contains("phone_inbox"), "{error}");
}

#[test]
fn the_hours_inbox_is_optional() {
    let file =
        PhoneFile::parse("chatwoot: { phone_inbox: 2 }\ntransfer: { mode: goto }\n").unwrap();

    assert_eq!(file.chatwoot.hours_inbox, None);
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
fn an_unknown_transfer_mode_is_an_error() {
    let error =
        PhoneFile::parse(&format!("{INBOXES}transfer: {{ mode: carrier-pigeon }}\n")).unwrap_err();

    assert!(error.contains("carrier-pigeon"), "{error}");
}

fn refused(file: &PhoneFile, asked: &str) -> Option<TransferRefusal> {
    file.transfer_line(asked).err()
}

#[test]
fn an_internal_extension_goes_through_and_is_named_by_the_department_that_has_it() {
    let file = file(DEPARTMENTS);

    assert_eq!(file.transfer_line("1102"), Ok(line("service", "1102")));
    assert_eq!(file.transfer_line(" 1101 "), Ok(line("sales", "1101")));
    // No department has it: the note says the extension.
    assert_eq!(
        file.transfer_line("1199"),
        Ok(line("extension 1199", "1199"))
    );
}

#[test]
fn by_default_only_three_to_five_digits_go_through_and_an_outside_number_never_does() {
    let file = file("transfer: { mode: goto }\n");

    for asked in [
        "+12015550100",
        "2015550100",
        "12",
        "123456",
        "11 01",
        "ext1101",
        "1101;rm",
        "*72",
        "sip:1101@pbx.example",
        "",
    ] {
        assert_eq!(
            file.transfer_line(asked),
            Err(TransferRefusal::NotAllowed),
            "{asked:?}"
        );
    }
}

#[test]
fn the_phone_file_sets_which_extensions_are_allowed_and_the_pattern_must_match_all_of_it() {
    let file = file("transfer: { mode: goto, extension_pattern: '2[0-9]{3}|9000' }\n");

    assert_eq!(
        file.transfer_line("2301"),
        Ok(line("extension 2301", "2301"))
    );
    assert_eq!(
        file.transfer_line("9000"),
        Ok(line("extension 9000", "9000"))
    );
    for asked in ["1101", "23010", "x2301", "90001"] {
        assert_eq!(
            refused(&file, asked),
            Some(TransferRefusal::NotAllowed),
            "{asked:?}"
        );
    }
}

#[test]
fn a_pattern_that_is_not_a_regular_expression_is_an_error() {
    let error = PhoneFile::parse(&format!(
        "{INBOXES}transfer: {{ mode: goto, extension_pattern: '[0-9' }}\n"
    ))
    .unwrap_err();

    assert!(error.contains("extension_pattern"), "{error}");
}

#[test]
fn an_allowed_extension_the_phone_cannot_dial_has_no_line() {
    let file = file("transfer: { mode: goto, extension_pattern: '[a-z]{3}' }\n");

    assert_eq!(refused(&file, "abc"), Some(TransferRefusal::NoLine));
}

#[test]
fn a_test_target_takes_every_transfer_and_is_a_tel_uri_or_bare_digits() {
    for target in ["8610", " tel:8610 ", "sip:8610@pbx.example"] {
        let file = file(&format!(
            "transfer: {{ mode: goto, test_target: '{target}' }}\ndepartments:\n  sales: '1101'\n"
        ));

        assert_eq!(
            file.transfer_line("1101"),
            Ok(line("sales", "8610")),
            "{target:?}"
        );
    }
}

#[test]
fn a_test_target_does_not_let_an_outside_number_through() {
    let file = file("transfer: { mode: goto, test_target: '8610' }\n");

    assert_eq!(
        refused(&file, "+12015550100"),
        Some(TransferRefusal::NotAllowed)
    );
}

#[test]
fn a_test_target_that_holds_no_digits_has_no_line() {
    let file = file(
        "transfer: { mode: goto, test_target: 'sip:desk@pbx.example' }\ndepartments:\n  sales: '1101'\n",
    );

    assert_eq!(refused(&file, "1101"), Some(TransferRefusal::NoLine));
}

#[test]
fn a_failed_answer_goes_to_the_failure_extension_else_to_the_operator_department() {
    let own = file(
        "transfer: { mode: goto, failure_extension: '1500' }\ndepartments:\n  operator: '1107'\n",
    );
    let operator = file(DEPARTMENTS);
    let none = file("transfer: { mode: goto }\n");

    assert_eq!(own.failure_line(), Some(line("extension 1500", "1500")));
    assert_eq!(operator.failure_line(), Some(line("operator", "1107")));
    assert_eq!(none.failure_line(), None);
}
