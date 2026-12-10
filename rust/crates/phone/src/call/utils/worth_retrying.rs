use crate::assistant::AssistantError;

/// Whether a failed ask is worth another try: the model, Open WebUI or Agno failed, which a later
/// try or another model may not. A wrong token or key, an answer in a shape the program cannot
/// read, or a run that waits for a person's yes does not get better; the caller goes to a person
/// at once.
pub fn worth_retrying(error: &AssistantError) -> bool {
    match error {
        AssistantError::OpenWebUi(error) => open_webui_worth_retrying(error),
        AssistantError::Agno(error) => agno_worth_retrying(error),
        AssistantError::Panicked(_) | AssistantError::Timeout => true,
        AssistantError::NoSession => false,
    }
}

/// Whether the same model is asked once more after a short pause. Not after a timeout: a model
/// that was slow once is no faster the second time, and the caller has waited long enough.
pub fn worth_retrying_the_same_model(error: &AssistantError) -> bool {
    worth_retrying(error) && !error.is_timeout()
}

fn open_webui_worth_retrying(error: &open_webui::Error) -> bool {
    use open_webui::Error;
    match error {
        Error::ModelFailed(_)
        | Error::Timeout
        | Error::SocketClosed
        | Error::Socket(_)
        | Error::Http(_)
        | Error::Middleware(_)
        | Error::EmptyAnswer => true,
        Error::Api { status, .. } => server_failed(*status),
        Error::Json(_) | Error::Unexpected(_) | Error::InvalidToken | Error::TooManyPages(_) => {
            false
        }
    }
}

fn agno_worth_retrying(error: &agno::Error) -> bool {
    use agno::Error;
    match error {
        Error::RunFailed(_)
        | Error::Cancelled(_)
        | Error::Timeout
        | Error::Http(_)
        | Error::Stream(_)
        | Error::StreamEnded
        | Error::EmptyAnswer => true,
        Error::Api { status, .. } => server_failed(*status),
        Error::Json(_) | Error::Paused | Error::InvalidKey(_) => false,
    }
}

fn server_failed(status: u16) -> bool {
    status == 429 || status >= 500
}

#[cfg(test)]
mod tests {
    use super::{worth_retrying, worth_retrying_the_same_model};
    use crate::assistant::AssistantError;

    fn open_webui(error: open_webui::Error) -> AssistantError {
        AssistantError::OpenWebUi(error)
    }

    fn agno(error: agno::Error) -> AssistantError {
        AssistantError::Agno(error)
    }

    fn open_webui_api(status: u16) -> AssistantError {
        open_webui(open_webui::Error::Api {
            status,
            body: String::new(),
        })
    }

    fn agno_api(status: u16) -> AssistantError {
        agno(agno::Error::Api {
            status,
            body: String::new(),
        })
    }

    /// The reasons are from the design of the phone's failure steps, not from this code.
    #[test]
    fn a_model_or_server_that_failed_is_worth_another_try() {
        let rate_limited = open_webui(open_webui::Error::ModelFailed(
            "Token rate limit exceeded".into(),
        ));
        for error in [
            rate_limited,
            open_webui(open_webui::Error::Timeout),
            open_webui(open_webui::Error::SocketClosed),
            open_webui(open_webui::Error::Socket("no answer to the connect".into())),
            open_webui(open_webui::Error::Middleware("retries used up".into())),
            open_webui(open_webui::Error::EmptyAnswer),
            open_webui_api(429),
            open_webui_api(500),
            open_webui_api(503),
            agno(agno::Error::RunFailed("model overloaded".into())),
            agno(agno::Error::Timeout),
            agno(agno::Error::StreamEnded),
            agno(agno::Error::EmptyAnswer),
            agno_api(429),
            agno_api(502),
            AssistantError::Panicked("index out of bounds".into()),
            AssistantError::Timeout,
        ] {
            assert!(worth_retrying(&error), "{error:?}");
        }
    }

    #[test]
    fn a_wrong_token_or_a_shape_the_program_cannot_read_is_not() {
        for error in [
            open_webui_api(401),
            open_webui_api(403),
            open_webui_api(400),
            open_webui_api(404),
            open_webui(open_webui::Error::InvalidToken),
            open_webui(open_webui::Error::Unexpected("no id".into())),
            open_webui(open_webui::Error::TooManyPages(100)),
            open_webui(open_webui::Error::Json(
                serde_json::from_str::<u8>("x").unwrap_err(),
            )),
            agno_api(401),
            agno_api(403),
            agno_api(404),
            agno(agno::Error::Paused),
            agno(agno::Error::InvalidKey("not a key".into())),
            AssistantError::NoSession,
        ] {
            assert!(!worth_retrying(&error), "{error:?}");
        }
    }

    #[test]
    fn a_timeout_is_not_asked_of_the_same_model_again_but_a_failure_is() {
        assert!(!worth_retrying_the_same_model(&open_webui(
            open_webui::Error::Timeout
        )));
        assert!(!worth_retrying_the_same_model(&agno(agno::Error::Timeout)));
        assert!(!worth_retrying_the_same_model(&AssistantError::Timeout));
        assert!(worth_retrying_the_same_model(&open_webui(
            open_webui::Error::ModelFailed("Token rate limit exceeded".into())
        )));
        assert!(!worth_retrying_the_same_model(&open_webui_api(401)));
    }
}
