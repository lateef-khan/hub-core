use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use super::OpenGuard;

fn guard() -> (OpenGuard, Arc<Mutex<Duration>>) {
    let start = Instant::now();
    let moved = Arc::new(Mutex::new(Duration::ZERO));
    let seen = Arc::clone(&moved);
    let guard = OpenGuard::new(Arc::new(move || start + *seen.lock().unwrap()));
    (guard, moved)
}

#[test]
fn a_fourth_open_by_one_person_in_a_minute_is_refused() {
    let (guard, _) = guard();

    assert!(guard.try_open("pat@example.test"));
    assert!(guard.try_open("pat@example.test"));
    assert!(guard.try_open("pat@example.test"));
    assert!(!guard.try_open("pat@example.test"));
}

#[test]
fn the_count_is_per_person() {
    let (guard, _) = guard();
    for _ in 0..3 {
        guard.try_open("pat@example.test");
    }

    assert!(guard.try_open("sam@example.test"));
}

#[test]
fn the_count_ends_after_a_minute() {
    let (guard, moved) = guard();
    for _ in 0..3 {
        guard.try_open("pat@example.test");
    }
    assert!(!guard.try_open("pat@example.test"));

    *moved.lock().unwrap() += Duration::from_secs(61);

    assert!(guard.try_open("pat@example.test"));
}
