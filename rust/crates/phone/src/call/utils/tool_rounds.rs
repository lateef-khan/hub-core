use std::time::Duration;

/// Tool calls that begin this close together were asked for in one model round.
pub(super) const SAME_ROUND: Duration = Duration::from_millis(300);

/// How many model rounds asked for tools, given when each tool began (time since the turn began,
/// oldest first). The model asks for its tools of one round together, so tools that begin within
/// 300 ms of each other count as one.
pub fn tool_rounds(starts: &[Duration]) -> usize {
    starts
        .iter()
        .enumerate()
        .filter(|&(index, &start)| {
            index == 0 || start.saturating_sub(starts[index - 1]) > SAME_ROUND
        })
        .count()
}

#[cfg(test)]
mod tests {
    use std::time::Duration;

    use super::tool_rounds;

    fn at(millis: &[u64]) -> Vec<Duration> {
        millis.iter().map(|&ms| Duration::from_millis(ms)).collect()
    }

    #[test]
    fn a_turn_with_no_tools_has_no_tool_rounds() {
        assert_eq!(tool_rounds(&[]), 0);
    }

    #[test]
    fn tools_that_begin_apart_are_a_round_each() {
        assert_eq!(tool_rounds(&at(&[1_200, 5_100, 9_900])), 3);
    }

    #[test]
    fn tools_that_begin_together_are_one_round() {
        assert_eq!(tool_rounds(&at(&[1_200, 1_210, 1_450])), 1);
        assert_eq!(tool_rounds(&at(&[1_200, 1_210, 6_000, 6_020])), 2);
    }
}
