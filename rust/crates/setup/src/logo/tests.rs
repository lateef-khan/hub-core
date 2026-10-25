use super::*;

#[test]
fn a_png_becomes_a_base64_data_uri() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("logo.png");
    // The 8 signature bytes, then "abc": base64 of these 11 bytes, worked out by hand.
    std::fs::write(&path, b"\x89PNG\r\n\x1a\nabc").unwrap();

    let logo = Logo::load(&path).unwrap();

    assert_eq!(logo.data_uri(), "data:image/png;base64,iVBORw0KGgphYmM=");
}

#[test]
fn an_svg_logo_stops_setup_and_names_the_file() {
    let dir = tempfile::tempdir().unwrap();
    let path = dir.path().join("logo.svg");
    std::fs::write(&path, "<svg xmlns='http://www.w3.org/2000/svg'/>").unwrap();

    let error = Logo::load(&path).unwrap_err().to_string();

    assert!(error.contains("logo.svg"), "{error}");
    assert!(error.contains("refuses an SVG"), "{error}");
}
