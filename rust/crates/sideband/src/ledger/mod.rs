//! Turns the two transcripts of a call, which arrive a few words at a time, into lines.

mod line;
mod speaker;

pub use line::Line;
pub use speaker::Speaker;

/// A caller line is held until the voice says more than a back-channel ("Mm.", "Okay."), so a
/// sound in the middle of the caller's sentence does not split it in two. A line that has gone
/// quiet is closed with [`Ledger::flush`].
#[derive(Debug, Default)]
pub struct Ledger {
    open: Option<(Speaker, String)>,
    held: String,
}

/// An agent line of this many words or fewer is a back-channel.
const BACK_CHANNEL_WORDS: usize = 2;

impl Ledger {
    pub fn new() -> Self {
        Self::default()
    }

    /// Adds words to the line of `speaker`. When the other side was speaking, that line closes.
    pub fn hear(&mut self, speaker: Speaker, delta: &str) -> Vec<Line> {
        let mut lines = Vec::new();
        if self.open.as_ref().is_some_and(|(open, _)| *open != speaker) {
            lines = self.close(false);
        }
        self.open
            .get_or_insert_with(|| (speaker, String::new()))
            .1
            .push_str(delta);
        lines
    }

    /// Closes the open line and gives everything held: when the call goes quiet, when the
    /// voice hands the caller's words to the model, and at the end.
    pub fn flush(&mut self) -> Vec<Line> {
        self.close(true)
    }

    fn close(&mut self, all: bool) -> Vec<Line> {
        let (speaker, text) = match self.open.take() {
            Some((speaker, text)) => (Some(speaker), text.trim().to_owned()),
            None => (None, String::new()),
        };
        match speaker {
            Some(Speaker::Caller) => {
                if !text.is_empty() {
                    if !self.held.is_empty() {
                        self.held.push(' ');
                    }
                    self.held.push_str(&text);
                }
                if !all {
                    return Vec::new();
                }
            }
            Some(Speaker::Agent) => {
                let back_channel = text.split_whitespace().count() <= BACK_CHANNEL_WORDS;
                if !all && !self.held.is_empty() && back_channel {
                    return Vec::new();
                }
            }
            None => {}
        }

        let mut lines = Vec::new();
        let caller = std::mem::take(&mut self.held);
        if !caller.is_empty() {
            lines.push(Line {
                speaker: Speaker::Caller,
                text: caller,
            });
        }
        if speaker == Some(Speaker::Agent) && !text.is_empty() {
            lines.push(Line {
                speaker: Speaker::Agent,
                text,
            });
        }
        lines
    }
}

#[cfg(test)]
mod tests;
