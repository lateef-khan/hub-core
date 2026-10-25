// figment's Jail closure must return figment::Error, which is large.
#![allow(clippy::result_large_err)]

use figment::Jail;
use serde::Deserialize;

use crate::{SettingsError, load};

#[derive(Debug, PartialEq, Deserialize)]
struct S {
    a: u32,
    b: String,
}

#[test]
fn missing_setting_names_the_variable() {
    Jail::expect_with(|jail| {
        jail.set_env("TEST_A", "1");

        let error = load::<S>("TEST_").unwrap_err();

        assert_eq!(
            error,
            SettingsError::Missing {
                name: "TEST_B".into()
            }
        );
        assert_eq!(error.to_string(), "TEST_B is not set");
        Ok(())
    });
}

#[test]
fn present_settings_load() {
    Jail::expect_with(|jail| {
        jail.set_env("TEST_A", "1");
        jail.set_env("TEST_B", "x");

        let settings = load::<S>("TEST_").unwrap();

        assert_eq!(
            settings,
            S {
                a: 1,
                b: "x".into()
            }
        );
        Ok(())
    });
}

#[test]
fn a_text_setting_of_digits_keeps_its_leading_zero() {
    Jail::expect_with(|jail| {
        jail.set_env("TEST_A", "7");
        jail.set_env("TEST_B", "0123456789");

        let settings = load::<S>("TEST_").unwrap();

        assert_eq!(
            settings,
            S {
                a: 7,
                b: "0123456789".into()
            }
        );
        Ok(())
    });
}

#[test]
fn blank_required_setting_is_missing() {
    Jail::expect_with(|jail| {
        jail.set_env("TEST_A", "1");
        jail.set_env("TEST_B", "");

        let error = load::<S>("TEST_").unwrap_err();

        assert_eq!(
            error,
            SettingsError::Missing {
                name: "TEST_B".into()
            }
        );
        Ok(())
    });
}

#[test]
fn blank_number_is_missing_not_invalid() {
    Jail::expect_with(|jail| {
        jail.set_env("TEST_A", "  ");
        jail.set_env("TEST_B", "x");

        let error = load::<S>("TEST_").unwrap_err();

        assert_eq!(
            error,
            SettingsError::Missing {
                name: "TEST_A".into()
            }
        );
        Ok(())
    });
}

#[test]
fn blank_optional_setting_is_none() {
    #[derive(Debug, PartialEq, Deserialize)]
    struct Optional {
        a: Option<String>,
    }

    Jail::expect_with(|jail| {
        jail.set_env("TEST_A", "");

        assert_eq!(load::<Optional>("TEST_").unwrap(), Optional { a: None });
        Ok(())
    });
}
