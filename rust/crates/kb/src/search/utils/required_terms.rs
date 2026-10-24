use std::sync::LazyLock;

use regex::Regex;

static WORD: LazyLock<Regex> = LazyLock::new(|| Regex::new("[a-z0-9]+").expect("a valid pattern"));

static CODES: LazyLock<[Regex; 3]> = LazyLock::new(|| {
    [
        Regex::new("^[a-z]{1,4}[0-9]{1,3}$").expect("a valid pattern"),
        Regex::new("^[0-9]{1,4}[a-z]{1,3}$").expect("a valid pattern"),
        Regex::new("^[a-z]{1,5}[0-9]{1,4}[a-z]{0,4}$").expect("a valid pattern"),
    ]
});

/// The identifier codes in a question: lowercase words shaped like `x80`, `40t` or `ab12c`.
/// A card must hold every one of them to answer the question.
pub(crate) fn required_terms(query: &str) -> Vec<String> {
    let lower = query.to_lowercase();
    let mut terms: Vec<String> = Vec::new();
    for word in WORD.find_iter(&lower).map(|found| found.as_str()) {
        if CODES.iter().any(|code| code.is_match(word)) && !terms.iter().any(|term| term == word) {
            terms.push(word.to_owned());
        }
    }
    terms
}

#[cfg(test)]
mod tests {
    use super::required_terms;

    #[test]
    fn model_codes_are_found() {
        assert_eq!(required_terms("console for my X80 2021"), ["x80"]);
    }

    #[test]
    fn a_year_range_is_not_a_code() {
        assert!(required_terms("LCR-2023 belt").is_empty());
    }

    #[test]
    fn two_codes_keep_their_order() {
        assert_eq!(required_terms("ab8 and 120z"), ["ab8", "120z"]);
    }

    #[test]
    fn a_code_asked_twice_counts_once() {
        assert_eq!(required_terms("x80 manual for the x80"), ["x80"]);
    }
}
