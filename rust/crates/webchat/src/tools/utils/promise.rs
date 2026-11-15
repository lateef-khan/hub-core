/// What the visitor is told after the hand-off: a person replies here. It says nothing of the
/// office hours; the model checked the clock tool before it asked.
pub fn promise(conversation: u64) -> String {
    format!("A person from our team will reply here in this chat. Your code is {conversation}.")
}
