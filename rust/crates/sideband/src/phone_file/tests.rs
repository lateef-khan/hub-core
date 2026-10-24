use super::PhoneFile;

#[test]
fn the_inboxes_are_read_and_the_idle_time_defaults_to_an_hour() {
    let file = PhoneFile::parse("chatwoot:\n  phone_inbox: 2\n  hours_inbox: 1\n").unwrap();

    assert_eq!(file.chatwoot.phone_inbox, 2);
    assert_eq!(file.chatwoot.hours_inbox, 1);
    assert_eq!(file.call_chat_idle_minutes, 60);
}

#[test]
fn the_idle_time_can_be_set() {
    let file = PhoneFile::parse(
        "chatwoot: { phone_inbox: 2, hours_inbox: 1 }\ncall_chat_idle_minutes: 30\n",
    )
    .unwrap();

    assert_eq!(file.call_chat_idle_minutes, 30);
}

#[test]
fn a_missing_inbox_is_an_error_that_names_it() {
    let error = PhoneFile::parse("chatwoot:\n  phone_inbox: 2\n").unwrap_err();

    assert!(error.contains("hours_inbox"), "{error}");
}
