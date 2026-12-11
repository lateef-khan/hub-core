use std::num::NonZeroU32;

use governor::{DefaultDirectRateLimiter, Quota, RateLimiter};

/// Every GoTo request of this feature waits its turn here. GoTo allows 10 requests a second per
/// API and key, and the call log uses the same key, so this feature takes at most half.
/// <https://developer.goto.com/guides/References/Ref-Rate-Limits/>
pub(crate) type Limiter = DefaultDirectRateLimiter;

const PER_SECOND: NonZeroU32 = NonZeroU32::new(5).unwrap();

/// GoTo's Contact Center Analytics answered 429 after about ten quick requests, then let about
/// one through every five seconds (measured 2026-12-10; GoTo publishes no number).
const CONTACT_CENTER_PER_MINUTE: NonZeroU32 = NonZeroU32::new(10).unwrap();
const CONTACT_CENTER_BURST: NonZeroU32 = NonZeroU32::new(8).unwrap();

/// The background walk over older calls takes at most this share of [`PER_SECOND`], so asks keep
/// the rest.
const WALK_PER_SECOND: NonZeroU32 = NonZeroU32::new(1).unwrap();

pub(crate) fn limiter() -> Limiter {
    RateLimiter::direct(Quota::per_second(PER_SECOND))
}

pub(crate) fn walk_limiter() -> Limiter {
    RateLimiter::direct(Quota::per_second(WALK_PER_SECOND))
}

pub(crate) fn contact_center_limiter() -> Limiter {
    RateLimiter::direct(
        Quota::per_minute(CONTACT_CENTER_PER_MINUTE).allow_burst(CONTACT_CENTER_BURST),
    )
}
