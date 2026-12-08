/// `value` rounded to `places` decimal places.
pub(crate) fn rounded(value: f64, places: i32) -> f64 {
    let scale = 10f64.powi(places);
    (value * scale).round() / scale
}

/// `part / whole` to 3 places; `None` when `whole` is 0.
pub(crate) fn rate(part: u32, whole: u32) -> Option<f64> {
    (whole > 0).then(|| rounded(f64::from(part) / f64::from(whole), 3))
}

/// The mean of `count` values that add up to `total`, to 1 place; `None` when there are none.
// Totals here are seconds or milliseconds of calls, far below the 2^52 where f64 loses digits.
#[expect(clippy::cast_precision_loss)]
pub(crate) fn mean(total: u64, count: u32) -> Option<f64> {
    (count > 0).then(|| rounded(total as f64 / f64::from(count), 1))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_rate_has_three_places_and_none_without_a_whole() {
        assert_eq!(rate(2, 3), Some(0.667));
        assert_eq!(rate(0, 0), None);
    }

    #[test]
    fn a_mean_has_one_place_and_none_without_values() {
        assert_eq!(mean(3014, 5), Some(602.8));
        assert_eq!(mean(0, 0), None);
    }
}
