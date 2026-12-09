use agno::{Error, RunKey};
use secrecy::SecretString;

#[test]
fn a_text_that_is_not_an_ed25519_key_is_refused() {
    let public_key = "-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEA11qYAYKxCrfVS/7TyWQHOg7hcvPapiMlrwIaaPcHURo=\n-----END PUBLIC KEY-----\n";

    let error = RunKey::from_pem(&SecretString::from(public_key)).unwrap_err();

    assert!(matches!(error, Error::InvalidKey(_)), "{error:?}");
}

#[test]
fn the_key_never_shows_in_debug() {
    let key = RunKey::from_pem(&SecretString::from(
        "-----BEGIN PRIVATE KEY-----\nMC4CAQAwBQYDK2VwBCIEIJ1hsZ3v/VpguoRK9JLsLMREScVpezJpGXA7rAMcrn9g\n-----END PRIVATE KEY-----\n",
    ))
    .unwrap();

    assert_eq!(format!("{key:?}"), "RunKey(..)");
}
