/// The kind of conversation a hand-off makes: open, and held by nobody.
pub(in crate::alerts) const UNASSIGNED: &str = "unassigned";

/// The audio setting with `unassigned` in it. A sound for every conversation already covers
/// it, and the kinds the user chose stay. The dashboard writes the kinds joined by `+`, and
/// `none` for no sound.
pub(in crate::alerts) fn audio_with(current: Option<&str>) -> String {
    let mut kinds: Vec<&str> = Vec::new();
    for kind in current.unwrap_or_default().split('+').map(str::trim) {
        if !kind.is_empty() && kind != "none" && !kinds.contains(&kind) {
            kinds.push(kind);
        }
    }
    if !kinds.contains(&"all") && !kinds.contains(&UNASSIGNED) {
        kinds.push(UNASSIGNED);
    }
    kinds.join("+")
}

#[cfg(test)]
mod tests {
    use super::audio_with;

    #[test]
    fn the_sound_for_the_unassigned_is_added_to_what_the_user_chose() {
        let cases = [
            (None, "unassigned"),
            (Some(""), "unassigned"),
            (Some("none"), "unassigned"),
            (Some("assigned"), "assigned+unassigned"),
            (Some("assigned+notme"), "assigned+notme+unassigned"),
            (Some("none+assigned"), "assigned+unassigned"),
            (Some("unassigned+notme"), "unassigned+notme"),
            (Some("all"), "all"),
        ];

        for (current, expected) in cases {
            assert_eq!(audio_with(current), expected, "from {current:?}");
        }
    }
}
