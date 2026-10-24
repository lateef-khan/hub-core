//! Open WebUI reads a tool's or filter's title and description from the docstring that opens
//! the file:
//!
//! ```text
//! """
//! title: Phone call
//! description: The phone agent's call tools.
//! """
//! ```

#[derive(Debug, Default, PartialEq, Eq)]
pub(crate) struct Frontmatter {
    pub title: Option<String>,
    pub description: Option<String>,
}

pub(crate) fn parse(python: &str) -> Frontmatter {
    let mut found = Frontmatter::default();
    let Some(rest) = python.trim_start().strip_prefix("\"\"\"") else {
        return found;
    };
    let block = rest.split("\"\"\"").next().unwrap_or_default();
    for line in block.lines() {
        match line.split_once(':') {
            Some(("title", value)) => found.title = Some(value.trim().to_owned()),
            Some(("description", value)) => found.description = Some(value.trim().to_owned()),
            _ => {}
        }
    }
    found
}

#[cfg(test)]
mod tests {
    use super::*;

    // The docstrings of the experiment's two Open WebUI files.
    #[test]
    fn title_and_description_come_from_the_opening_docstring() {
        let python = "\"\"\"\ntitle: Model tools on API calls\ndescription: Gives an API call the tools saved on its model, the same as the chat screen does.\n\"\"\"\n\n\nclass Filter:\n    pass\n";

        assert_eq!(
            parse(python),
            Frontmatter {
                title: Some("Model tools on API calls".into()),
                description: Some(
                    "Gives an API call the tools saved on its model, the same as the chat screen does."
                        .into()
                ),
            }
        );
    }

    #[test]
    fn a_file_with_no_docstring_has_none() {
        assert_eq!(parse("import aiohttp\n"), Frontmatter::default());
    }
}
