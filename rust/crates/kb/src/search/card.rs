/// A card ready for the model.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Card {
    pub id: String,
    pub body: String,
    /// `<source title>, <locator>`, or whichever of the two the card has.
    pub citation: Option<String>,
    /// The card came from the best card's links, not from the search.
    pub linked: bool,
}
