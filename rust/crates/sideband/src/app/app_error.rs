/// Why the program cannot be set up.
#[derive(Debug, thiserror::Error)]
pub enum AppError {
    #[error("the webhook secret is not valid: {0}")]
    WebhookSecret(#[from] standardwebhooks::WebhookError),
    #[error("transfer mode goto needs a phone system, and none was given")]
    NoPhoneSystem,
}
