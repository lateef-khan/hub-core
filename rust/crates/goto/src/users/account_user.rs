use serde::Deserialize;
use serde_with::{DefaultOnNull, VecSkipError, serde_as};

use crate::models::LineOwner;

/// One user of `GET users/v1/users`, with the lines they own.
#[serde_as]
#[derive(Deserialize)]
#[serde(rename_all = "camelCase")]
pub(super) struct AccountUser {
    user_key: Option<String>,
    #[serde_as(as = "DefaultOnNull<VecSkipError<_>>")]
    #[serde(default)]
    lines: Vec<UserLine>,
}

#[derive(Deserialize)]
struct UserLine {
    id: Option<String>,
    /// The extension.
    number: Option<String>,
    /// The name GoTo shows for the line.
    name: Option<String>,
}

impl AccountUser {
    /// Each of the user's lines that has an id; none when the user has no key.
    pub(super) fn line_owners(self) -> impl Iterator<Item = LineOwner> {
        let user_key = self.user_key;
        self.lines.into_iter().filter_map(move |line| {
            Some(LineOwner {
                line_id: line.id?,
                extension: line.number.unwrap_or_default(),
                name: line.name,
                user_key: user_key.clone()?,
            })
        })
    }
}
