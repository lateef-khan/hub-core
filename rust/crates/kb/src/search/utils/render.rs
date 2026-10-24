use crate::search::Card;
use crate::search::notices::CITE;

/// The cards as one text for the model: numbered, each with its source, and the citation rule
/// at the end.
pub(crate) fn render(cards: &[Card]) -> String {
    let mut out = String::new();
    for (index, card) in cards.iter().enumerate() {
        let source = card.citation.as_deref().unwrap_or("unknown source");
        let linked = if card.linked {
            " (linked from card 1)"
        } else {
            ""
        };
        out.push_str(&format!(
            "[{}] Source: {source}{linked}\n{}\n\n",
            index + 1,
            card.body.trim()
        ));
    }
    out.push_str(CITE);
    out
}

#[cfg(test)]
mod tests {
    use super::render;
    use crate::search::Card;

    fn card(id: &str, body: &str, citation: Option<&str>, linked: bool) -> Card {
        Card {
            id: id.into(),
            body: body.into(),
            citation: citation.map(str::to_owned),
            linked,
        }
    }

    // The experiment's `kb` answered a hit and a linked card in this layout.
    #[test]
    fn cards_are_numbered_with_their_citation() {
        let cards = [
            card("a", "Press and hold Start.\n", Some("Manual, p. 4"), false),
            card("b", "Reset the console.", None, true),
        ];

        assert_eq!(
            render(&cards),
            "[1] Source: Manual, p. 4\nPress and hold Start.\n\n\
             [2] Source: unknown source (linked from card 1)\nReset the console.\n\n\
             Name the source document when you use it. Do not invent a link."
        );
    }
}
