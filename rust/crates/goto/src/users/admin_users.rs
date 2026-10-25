use serde::Deserialize;

/// One page of the Admin API's users.
#[derive(Deserialize)]
pub(super) struct AdminUsers {
    #[serde(default)]
    results: Vec<AdminUser>,
}

#[derive(Deserialize)]
struct AdminUser {
    key: Option<String>,
    email: Option<String>,
}

impl AdminUsers {
    /// How many users the page holds, with or without an email.
    pub(super) fn len(&self) -> usize {
        self.results.len()
    }

    /// The user key and email of each user that has both.
    pub(super) fn emails(self) -> impl Iterator<Item = (String, String)> {
        self.results.into_iter().filter_map(|user| {
            let email = user.email.filter(|email| !email.is_empty())?;
            Some((user.key?, email))
        })
    }
}
