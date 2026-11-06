use std::time::Duration;

use open_webui::models::ToolRun;

use super::tool_rounds::SAME_ROUND;

/// A backend tool that has ended: how it went and how long it took.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ToolEnd {
    pub name: String,
    pub ok: bool,
    pub took: Duration,
}

impl ToolEnd {
    pub fn millis(&self) -> u64 {
        u64::try_from(self.took.as_millis()).unwrap_or(u64::MAX)
    }

    /// The private note for staff when the tool failed. It holds no customer data.
    pub fn error_note(&self) -> String {
        format!(
            "⚠ The backend tool {} did not finish ok ({} ms).",
            self.name,
            self.millis()
        )
    }
}

/// How each tool of a turn ended. `started` has each tool's name and when it began (time since
/// the turn began, oldest first); `finished` is when the turn ended; `ran` is what the answer
/// says of the tools, which may be empty when the turn got no answer.
///
/// Open WebUI tells when a tool begins and the answer tells how they went, but nothing tells
/// when one tool ends. The model asks for the tools of one round together and asks for the next
/// round only once they are back, so a tool is taken to end when the next round begins, or when
/// the turn ends. A tool is ok when the answer lists it as ok; the answer's tools are matched to
/// the started ones by name, in order, and a tool the answer does not list is not ok. A tool the
/// answer lists but that was never seen to begin (its start was lost while the socket was down)
/// still ends, and is taken to have run for the whole turn.
pub fn tool_ends(
    started: &[(String, Duration)],
    finished: Duration,
    ran: &[ToolRun],
) -> Vec<ToolEnd> {
    let mut unmatched: Vec<&ToolRun> = ran.iter().collect();
    let mut ends: Vec<ToolEnd> = started
        .iter()
        .enumerate()
        .map(|(index, (name, began))| {
            let round_ends = started[index + 1..]
                .iter()
                .zip(&started[index..])
                .find(|((_, next), (_, before))| next.saturating_sub(*before) > SAME_ROUND)
                .map_or(finished, |((_, next), _)| *next);
            let ok = unmatched
                .iter()
                .position(|run| run.name == *name)
                .map(|position| unmatched.remove(position))
                .is_some_and(|run| run.ok);
            ToolEnd {
                name: name.clone(),
                ok,
                took: round_ends.saturating_sub(*began),
            }
        })
        .collect();

    ends.extend(unmatched.into_iter().map(|run| ToolEnd {
        name: run.name.clone(),
        ok: run.ok,
        took: finished,
    }));
    ends
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use open_webui::models::ToolRun;

    use super::{ToolEnd, tool_ends};

    fn started(tools: &[(&str, u64)]) -> Vec<(String, Duration)> {
        tools
            .iter()
            .map(|(name, ms)| ((*name).to_owned(), Duration::from_millis(*ms)))
            .collect()
    }

    fn ran(tools: &[(&str, bool)]) -> Vec<ToolRun> {
        tools
            .iter()
            .map(|(name, ok)| ToolRun {
                name: (*name).to_owned(),
                ok: *ok,
            })
            .collect()
    }

    fn end(name: &str, ok: bool, ms: u64) -> ToolEnd {
        ToolEnd {
            name: name.to_owned(),
            ok,
            took: Duration::from_millis(ms),
        }
    }

    #[test]
    fn a_turn_with_no_tools_has_no_ends() {
        assert_eq!(tool_ends(&[], Duration::from_secs(3), &[]), []);
    }

    // Two rounds: the first round's tools end when the second begins; the second, with the turn.
    #[test]
    fn a_round_ends_when_the_next_begins_and_the_last_when_the_turn_ends() {
        let ends = tool_ends(
            &started(&[
                ("kb-phone_search", 1_200),
                ("dab-phone_find", 1_250),
                ("kb-phone_search", 6_000),
            ]),
            Duration::from_millis(9_000),
            &ran(&[
                ("kb-phone_search", true),
                ("dab-phone_find", true),
                ("kb-phone_search", true),
            ]),
        );

        assert_eq!(
            ends,
            [
                end("kb-phone_search", true, 4_800),
                end("dab-phone_find", true, 4_750),
                end("kb-phone_search", true, 3_000),
            ]
        );
    }

    #[test]
    fn a_tool_the_answer_does_not_list_or_lists_as_failed_is_an_error() {
        let ends = tool_ends(
            &started(&[("kb-phone_search", 1_000), ("dab-phone_find", 1_000)]),
            Duration::from_millis(2_000),
            &ran(&[("kb-phone_search", false)]),
        );

        assert_eq!(
            ends.iter().map(|end| end.ok).collect::<Vec<_>>(),
            [false, false]
        );
    }

    #[test]
    fn the_same_tool_twice_is_matched_in_order() {
        let ends = tool_ends(
            &started(&[("kb-phone_search", 1_000), ("kb-phone_search", 5_000)]),
            Duration::from_millis(7_000),
            &ran(&[("kb-phone_search", false), ("kb-phone_search", true)]),
        );

        assert_eq!(
            ends.iter().map(|end| end.ok).collect::<Vec<_>>(),
            [false, true]
        );
    }

    // The socket dropped mid-turn, so only the first tool was seen to begin.
    #[test]
    fn a_listed_tool_that_was_not_seen_to_begin_still_ends_over_the_whole_turn() {
        let ends = tool_ends(
            &started(&[("kb-phone_search", 1_000)]),
            Duration::from_millis(7_000),
            &ran(&[("kb-phone_search", true), ("dab-phone_find", false)]),
        );

        assert_eq!(
            ends,
            [
                end("kb-phone_search", true, 6_000),
                end("dab-phone_find", false, 7_000),
            ]
        );
    }

    #[test]
    fn the_error_note_names_the_tool_and_the_time_and_nothing_else() {
        assert_eq!(
            end("kb-phone_search", false, 4_800).error_note(),
            "⚠ The backend tool kb-phone_search did not finish ok (4800 ms)."
        );
    }
}
