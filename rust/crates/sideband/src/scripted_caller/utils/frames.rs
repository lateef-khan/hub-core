/// 20 ms of PCM16 mono at 24 kHz.
pub const FRAME_BYTES: usize = 960;

/// The next frame of the caller's audio: the next `FRAME_BYTES` of `pending`, padded with
/// silence if it holds fewer, and a frame of silence when it holds none.
pub fn next_frame(pending: &mut Vec<u8>) -> Vec<u8> {
    let take = pending.len().min(FRAME_BYTES);
    let mut frame: Vec<u8> = pending.drain(..take).collect();
    frame.resize(FRAME_BYTES, 0);
    frame
}

#[cfg(test)]
mod tests {
    use super::{FRAME_BYTES, next_frame};

    #[test]
    fn a_line_is_cut_into_frames_and_the_last_is_padded_with_silence() {
        let mut pending = vec![7u8; FRAME_BYTES + 40];

        let first = next_frame(&mut pending);
        let second = next_frame(&mut pending);

        assert_eq!(first, vec![7u8; FRAME_BYTES]);
        assert_eq!(second.len(), FRAME_BYTES);
        assert_eq!(&second[..40], &[7u8; 40]);
        assert!(second[40..].iter().all(|byte| *byte == 0));
        assert!(pending.is_empty());
    }

    #[test]
    fn with_nothing_to_play_the_line_is_silent() {
        let mut pending = Vec::new();

        assert_eq!(next_frame(&mut pending), vec![0u8; FRAME_BYTES]);
    }

    // 20 ms of PCM16 mono at 24 kHz: 24000 samples a second x 2 bytes x 0.02 s.
    #[test]
    fn a_frame_is_twenty_milliseconds_of_audio() {
        assert_eq!(FRAME_BYTES, 24_000 * 2 / 50);
    }
}
