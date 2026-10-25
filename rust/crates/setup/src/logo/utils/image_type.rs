/// The `image/<this>` of a raster image Open WebUI accepts as a model picture, read from the
/// first bytes of the file (the file name can lie). The signatures are the formats' own.
pub(in crate::logo) fn of(bytes: &[u8]) -> Result<&'static str, &'static str> {
    if bytes.starts_with(b"\x89PNG\r\n\x1a\n") {
        Ok("png")
    } else if bytes.starts_with(b"\xff\xd8\xff") {
        Ok("jpeg")
    } else if bytes.starts_with(b"GIF87a") || bytes.starts_with(b"GIF89a") {
        Ok("gif")
    } else if bytes.len() >= 12 && &bytes[..4] == b"RIFF" && &bytes[8..12] == b"WEBP" {
        Ok("webp")
    } else if looks_like_svg(bytes) {
        Err("Open WebUI refuses an SVG picture; use a PNG, JPEG, GIF or WebP file")
    } else {
        Err("it is not a PNG, JPEG, GIF or WebP image")
    }
}

fn looks_like_svg(bytes: &[u8]) -> bool {
    let head = String::from_utf8_lossy(&bytes[..bytes.len().min(512)]);
    let head = head.trim_start_matches('\u{feff}').trim_start();
    head.starts_with("<svg") || (head.starts_with("<?xml") && head.contains("<svg"))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn each_accepted_format_is_known_by_its_own_signature() {
        assert_eq!(of(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR"), Ok("png"));
        assert_eq!(of(b"\xff\xd8\xff\xe0\0\x10JFIF"), Ok("jpeg"));
        assert_eq!(of(b"GIF89a\x01\0\x01\0"), Ok("gif"));
        assert_eq!(of(b"GIF87a\x01\0\x01\0"), Ok("gif"));
        assert_eq!(of(b"RIFF\x24\0\0\0WEBPVP8 "), Ok("webp"));
    }

    #[test]
    fn an_svg_is_refused_with_its_own_reason_even_with_an_xml_prolog() {
        let reason = "Open WebUI refuses an SVG picture; use a PNG, JPEG, GIF or WebP file";
        assert_eq!(
            of(b"<svg xmlns='http://www.w3.org/2000/svg'/>"),
            Err(reason)
        );
        assert_eq!(
            of(b"<?xml version=\"1.0\"?>\n<svg xmlns='http://www.w3.org/2000/svg'/>"),
            Err(reason)
        );
    }

    #[test]
    fn anything_else_is_not_an_image_we_can_send() {
        assert_eq!(
            of(b"RIFF\x24\0\0\0WAVEfmt "),
            Err("it is not a PNG, JPEG, GIF or WebP image")
        );
        assert_eq!(of(b""), Err("it is not a PNG, JPEG, GIF or WebP image"));
    }
}
