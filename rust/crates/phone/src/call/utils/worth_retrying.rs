use open_webui::Error;

/// Whether a failed ask is worth another try: the model or Open WebUI failed, which a later try
/// or another model may not. A wrong token or an answer in a shape the program cannot read does
/// not get better; the caller goes to a person at once.
pub fn worth_retrying(error: &Error) -> bool {
    match error {
        Error::ModelFailed(_)
        | Error::Timeout
        | Error::SocketClosed
        | Error::Socket(_)
        | Error::Http(_)
        | Error::Middleware(_)
        | Error::EmptyAnswer => true,
        Error::Api { status, .. } => *status == 429 || *status >= 500,
        Error::Json(_) | Error::Unexpected(_) | Error::InvalidToken | Error::TooManyPages(_) => {
            false
        }
    }
}

/// Whether the same model is asked once more after a short pause. Not after a timeout: a model
/// that was slow once is no faster the second time, and the caller has waited long enough.
pub fn worth_retrying_the_same_model(error: &Error) -> bool {
    worth_retrying(error) && !matches!(error, Error::Timeout)
}

#[cfg(test)]
mod tests {
    use open_webui::Error;

    use super::{worth_retrying, worth_retrying_the_same_model};

    fn api(status: u16) -> Error {
        Error::Api {
            status,
            body: String::new(),
        }
    }

    // The reasons are from the design of the phone's failure steps, not from this code.
    #[test]
    fn a_model_or_server_that_failed_is_worth_another_try() {
        // 11-10: Open WebUI passed on the provider's text of a 429.
        let rate_limited = Error::ModelFailed("Token rate limit exceeded".into());
        for error in [
            rate_limited,
            Error::Timeout,
            Error::SocketClosed,
            Error::Socket("no answer to the connect".into()),
            Error::Middleware("retries used up".into()),
            Error::EmptyAnswer,
            api(429),
            api(500),
            api(503),
        ] {
            assert!(worth_retrying(&error), "{error:?}");
        }
    }

    #[test]
    fn a_wrong_token_or_a_shape_the_program_cannot_read_is_not() {
        for error in [
            api(401),
            api(403),
            api(400),
            api(404),
            Error::InvalidToken,
            Error::Unexpected("no id".into()),
            Error::TooManyPages(100),
            Error::Json(serde_json::from_str::<u8>("x").unwrap_err()),
        ] {
            assert!(!worth_retrying(&error), "{error:?}");
        }
    }

    #[test]
    fn a_timeout_is_not_asked_of_the_same_model_again_but_a_failure_is() {
        assert!(!worth_retrying_the_same_model(&Error::Timeout));
        assert!(worth_retrying_the_same_model(&Error::ModelFailed(
            "Token rate limit exceeded".into()
        )));
        assert!(!worth_retrying_the_same_model(&api(401)));
    }
}
