use std::num::NonZeroU32;

use governor::{DefaultDirectRateLimiter, Quota, RateLimiter};

/// Every GoTo request of this feature waits its turn here. GoTo allows 10 requests a second per
/// API and key, and the call log uses the same key, so this feature takes at most half.
/// <https://developer.goto.com/guides/References/Ref-Rate-Limits/>
pub(crate) type Limiter = DefaultDirectRateLimiter;

const PER_SECOND: NonZeroU32 = NonZeroU32::new(5).unwrap();

pub(crate) fn limiter() -> Limiter {
    RateLimiter::direct(Quota::per_second(PER_SECOND))
}
