use std::fs;
use std::path::Path;

use open_webui::models::SkillFile;

use super::*;

fn write(path: &Path, text: &str) {
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, text).unwrap();
}

const VAT: &str =
    "---\nname: VAT rules\ndescription: How VAT is worked out\n---\n\n# VAT\nUse 20 percent.\n";

#[test]
fn skills_come_from_both_folders_with_their_head_files_and_text() {
    let dir = tempfile::tempdir().unwrap();
    let hub = dir.path().join("hub");
    let company = dir.path().join("skills");
    write(&hub.join("skills/excel-and-charts/SKILL.md"), "# Excel\n");
    write(&company.join("vat-rules/SKILL.md"), VAT);
    write(&company.join("vat-rules/scripts/calc.py"), "print(1)\n");
    write(&company.join("README.md"), "not a skill\n");
    write(&company.join("no-skill-md/notes.txt"), "not a skill\n");

    let files = SkillFiles::load(&hub, &company).unwrap();

    let vat = files.get("vat-rules").unwrap();
    assert_eq!(vat.name, "VAT rules");
    assert_eq!(vat.description, "How VAT is worked out");
    assert_eq!(vat.text, "# VAT\nUse 20 percent.");
    assert_eq!(
        vat.files,
        [
            SkillFile::text("SKILL.md", VAT),
            SkillFile::text("scripts/calc.py", "print(1)\n"),
        ]
    );
    let excel = files.get("excel-and-charts").unwrap();
    assert_eq!(excel.name, "excel-and-charts");
    assert_eq!(excel.description, "");
    assert!(files.get("no-skill-md").is_none());
    assert!(files.get("README.md").is_none());
}

#[test]
fn a_file_that_is_not_text_is_kept_as_base64() {
    let dir = tempfile::tempdir().unwrap();
    let company = dir.path().join("skills");
    write(&company.join("logo-rules/SKILL.md"), VAT);
    fs::write(
        company.join("logo-rules/logo.png"),
        [0x89, b'P', b'N', b'G', 0xff],
    )
    .unwrap();

    let files = SkillFiles::load(&dir.path().join("hub"), &company).unwrap();

    // 89 50 4E 47 FF in base64, by RFC 4648.
    assert_eq!(
        files.get("logo-rules").unwrap().files[1],
        SkillFile::base64("logo.png", "iVBOR/8=")
    );
}

#[test]
fn a_skill_in_both_folders_is_refused() {
    let dir = tempfile::tempdir().unwrap();
    let hub = dir.path().join("hub");
    let company = dir.path().join("skills");
    write(&hub.join("skills/vat-rules/SKILL.md"), "a");
    write(&company.join("vat-rules/SKILL.md"), "b");

    let error = SkillFiles::load(&hub, &company).unwrap_err();

    assert!(matches!(error, SkillFilesError::Twice { id } if id == "vat-rules"));
}

#[test]
fn a_head_that_is_not_yaml_is_refused() {
    let dir = tempfile::tempdir().unwrap();
    let company = dir.path().join("skills");
    write(
        &company.join("vat-rules/SKILL.md"),
        "---\nname: [oops\n---\ntext\n",
    );

    let error = SkillFiles::load(&dir.path().join("hub"), &company).unwrap_err();

    assert!(matches!(error, SkillFilesError::Head { .. }));
}

#[test]
fn folders_that_are_not_there_hold_nothing() {
    let dir = tempfile::tempdir().unwrap();

    let files = SkillFiles::load(&dir.path().join("hub"), &dir.path().join("skills")).unwrap();

    assert!(files.get("vat-rules").is_none());
}
