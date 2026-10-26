/// The voice reads at most this many characters of commentary at a time.
const PIECE: usize = 1500;

/// Splits an answer into pieces of at most `PIECE` characters, cutting at the last sentence end
/// that fits, else at the last space, else at the limit.
pub fn pieces(text: &str) -> Vec<String> {
    let mut out = Vec::new();
    let mut rest = text.trim();
    while rest.chars().count() > PIECE {
        let limit = rest
            .char_indices()
            .nth(PIECE)
            .map_or(rest.len(), |(index, _)| index);
        let head = &rest[..limit];
        let cut = head
            .match_indices([' ', '\n'])
            .map(|(index, _)| index)
            .rfind(|&index| index > 0 && matches!(head.as_bytes()[index - 1], b'.' | b'?' | b'!'))
            .or_else(|| head.rfind(' '))
            .unwrap_or(limit);
        out.push(rest[..cut].trim_end().to_owned());
        rest = rest[cut..].trim_start();
    }
    if !rest.is_empty() {
        out.push(rest.to_owned());
    }
    out
}

#[cfg(test)]
mod tests {
    use super::pieces;

    fn sentences(count: usize) -> String {
        (0..count)
            .map(|n| format!("This is sentence number {n:04} of the answer."))
            .collect::<Vec<_>>()
            .join(" ")
    }

    #[test]
    fn pieces_cut_at_sentence_end() {
        // 78 sentences of 43 characters with a space between them: 3,425 characters.
        let answer = sentences(78);
        assert!(answer.chars().count() > 3200);

        let pieces = pieces(&answer);

        assert_eq!(pieces.len(), 3);
        for piece in &pieces {
            assert!(piece.chars().count() <= 1500);
        }
        for piece in &pieces[..2] {
            assert!(piece.ends_with(['.', '?', '!']));
        }
        assert_eq!(pieces.join(" "), answer);
    }

    #[test]
    fn a_short_answer_is_one_piece() {
        assert_eq!(
            pieces("  The console is in stock.  "),
            ["The console is in stock."]
        );
    }

    #[test]
    fn nothing_to_say_is_no_piece() {
        assert!(pieces("   ").is_empty());
    }

    #[test]
    fn a_text_with_no_sentence_end_is_cut_at_a_space() {
        let words = vec!["word"; 400].join(" ");

        let pieces = pieces(&words);

        assert!(pieces.iter().all(|piece| piece.chars().count() <= 1500));
        assert!(
            pieces
                .iter()
                .all(|piece| piece.split(' ').all(|w| w == "word"))
        );
    }

    #[test]
    fn a_long_unbroken_text_is_cut_at_the_limit_on_a_character_edge() {
        let text = "é".repeat(3100);

        let pieces = pieces(&text);

        assert_eq!(pieces.len(), 3);
        assert_eq!(pieces[0].chars().count(), 1500);
        assert_eq!(pieces.concat(), text);
    }
}
