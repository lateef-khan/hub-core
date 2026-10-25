/// The scripts of the calls: `console,price,person;console,price,bye` is two calls, the first
/// playing three lines. A line is the name of a `.pcm` file.
pub fn parse_scripts(text: &str) -> Vec<Vec<String>> {
    text.split(';')
        .map(|script| {
            script
                .split(',')
                .map(str::trim)
                .filter(|line| !line.is_empty())
                .map(str::to_owned)
                .collect::<Vec<_>>()
        })
        .filter(|script| !script.is_empty())
        .collect()
}

#[cfg(test)]
mod tests {
    use super::parse_scripts;

    #[test]
    fn calls_are_split_at_semicolons_and_lines_at_commas() {
        assert_eq!(
            parse_scripts("console,price,person;console, bye"),
            [vec!["console", "price", "person"], vec!["console", "bye"]]
        );
    }

    #[test]
    fn empty_scripts_are_left_out() {
        assert_eq!(parse_scripts("console;;"), [vec!["console"]]);
        assert!(parse_scripts("").is_empty());
    }
}
