use std::fmt;

use chrono::NaiveDate;
use serde::de::{self, MapAccess, Visitor, value::MapAccessDeserializer};
use serde::{Deserialize, Deserializer};

/// A day the office is closed all day, such as a holiday. Written as `{ date, name }` or as the
/// date alone.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ClosedDate {
    pub date: NaiveDate,
    pub name: Option<String>,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Named {
    date: NaiveDate,
    name: Option<String>,
}

impl<'de> Deserialize<'de> for ClosedDate {
    fn deserialize<D: Deserializer<'de>>(deserializer: D) -> Result<Self, D::Error> {
        deserializer.deserialize_any(ClosedDateVisitor)
    }
}

struct ClosedDateVisitor;

impl<'de> Visitor<'de> for ClosedDateVisitor {
    type Value = ClosedDate;

    fn expecting(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str("a date such as 2026-11-26, or { date, name }")
    }

    fn visit_str<E: de::Error>(self, text: &str) -> Result<ClosedDate, E> {
        let date = text
            .parse()
            .map_err(|_| E::custom(format!("{text:?} is not a date such as 2026-11-26")))?;
        Ok(ClosedDate { date, name: None })
    }

    fn visit_map<A: MapAccess<'de>>(self, map: A) -> Result<ClosedDate, A::Error> {
        let named = Named::deserialize(MapAccessDeserializer::new(map))?;
        Ok(ClosedDate {
            date: named.date,
            name: named.name,
        })
    }
}
