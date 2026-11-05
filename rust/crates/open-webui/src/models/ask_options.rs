use std::collections::BTreeMap;

use super::Parent;

/// Where [`Completions::ask_with`](crate::Completions::ask_with) puts a question and what it
/// sends with it.
#[derive(Debug, Clone, Copy, Default)]
pub struct AskOptions<'a> {
    pub parent: Parent<'a>,
    /// Hidden from the model. A key is lower case with digits and `_`, and starts with a letter.
    /// Open WebUI saves them on the chat and its filters read them from
    /// `__metadata__["chat_variables"]`, in this request and in the later ones of the chat.
    pub chat_variables: Option<&'a BTreeMap<String, String>>,
}
