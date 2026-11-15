use std::collections::BTreeSet;

use async_trait::async_trait;

use super::{DepartmentsError, check};
use crate::phone_file::PhoneFile;
use crate::phone_system::PhoneSystem;

struct Extensions(Result<BTreeSet<String>, String>);

impl Extensions {
    fn of(numbers: &[&str]) -> Self {
        Self(Ok(numbers.iter().map(|n| (*n).to_owned()).collect()))
    }
}

#[async_trait]
impl PhoneSystem for Extensions {
    async fn blind_transfer(&self, _call: &str, _dial: &str) -> Result<(), String> {
        unreachable!("the check does not transfer")
    }

    async fn extension_numbers(&self) -> Result<BTreeSet<String>, String> {
        self.0.clone()
    }
}

fn phone(departments: &str) -> PhoneFile {
    PhoneFile::parse(&format!(
        "chatwoot: {{ phone_inbox: 2, hours_inbox: 1 }}\ntransfer: {{ mode: goto }}\ndepartments:\n{departments}"
    ))
    .unwrap()
}

// A department whose extension the phone system does not have is reported, and a value
// that is no extension is reported without asking the phone system.
#[tokio::test]
async fn missing_extension_stops_start() {
    let phone = phone("  sales: '1001'\n  service: '1101'\n");

    let error = check(&phone, &Extensions::of(&["1001"])).await.unwrap_err();

    assert_eq!(
        error,
        DepartmentsError::Missing(vec!["service: 1101".into()])
    );
    let shown = error.to_string();
    assert!(shown.contains("service: 1101"), "{shown}");
    assert!(!shown.contains("sales"), "{shown}");
}

#[tokio::test]
async fn a_department_that_is_no_extension_is_reported() {
    let phone = phone("  sales: '11 01'\n");

    let error = check(&phone, &Extensions(Err("never asked".into())))
        .await
        .unwrap_err();

    assert_eq!(
        error,
        DepartmentsError::NotDialable(vec!["sales: 11 01".into()])
    );
}

#[tokio::test]
async fn departments_the_phone_system_has_pass() {
    let phone = phone("  sales: '1001'\n  operator: '1107'\n");

    check(&phone, &Extensions::of(&["1001", "1107", "1200"]))
        .await
        .unwrap();
}

#[tokio::test]
async fn a_phone_system_that_cannot_be_read_stops_the_start() {
    let phone = phone("  sales: '1001'\n");

    let error = check(&phone, &Extensions(Err("GoTo answered 401".into())))
        .await
        .unwrap_err();

    assert_eq!(
        error,
        DepartmentsError::PhoneSystem("GoTo answered 401".into())
    );
}

// Every failed call goes to the failure extension, so it is checked as the departments are.
#[tokio::test]
async fn a_failure_extension_the_phone_system_does_not_have_stops_start() {
    let phone = PhoneFile::parse(
        "chatwoot: { phone_inbox: 2 }\ntransfer: { mode: goto, failure_extension: '1000' }\n",
    )
    .unwrap();

    let error = check(&phone, &Extensions::of(&["1001"])).await.unwrap_err();

    assert_eq!(
        error,
        DepartmentsError::Missing(vec!["failure_extension: 1000".into()])
    );
}
