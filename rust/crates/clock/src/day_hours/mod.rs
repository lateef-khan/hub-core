use chrono::NaiveTime;
use serde::Deserialize;

/// One day's opening hours, written `09:00-17:00` in the company's time zone.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Deserialize)]
#[serde(try_from = "String")]
pub struct DayHours {
    pub opens: NaiveTime,
    pub closes: NaiveTime,
}

impl DayHours {
    /// Whether `time` is inside the hours: at the opening minute, not at the closing one.
    pub fn contains(&self, time: NaiveTime) -> bool {
        self.opens <= time && time < self.closes
    }

    /// `09:00-17:00`.
    pub fn text(&self) -> String {
        format!(
            "{}-{}",
            self.opens.format("%H:%M"),
            self.closes.format("%H:%M")
        )
    }
}

impl TryFrom<String> for DayHours {
    type Error = String;

    fn try_from(text: String) -> Result<Self, Self::Error> {
        let invalid = || format!("{text:?} is not hours such as 09:00-17:00");
        let (opens, closes) = text.split_once('-').ok_or_else(invalid)?;
        let time = |part: &str| NaiveTime::parse_from_str(part.trim(), "%H:%M");
        let (opens, closes) = (
            time(opens).map_err(|_| invalid())?,
            time(closes).map_err(|_| invalid())?,
        );
        if closes <= opens {
            return Err(format!("{text:?} closes before it opens"));
        }
        Ok(Self { opens, closes })
    }
}
