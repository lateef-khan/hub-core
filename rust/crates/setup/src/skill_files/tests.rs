use std::fs;
use std::path::Path;

use open_webui::models::SkillFile;

use super::*;

fn write(path: &Path, text: &str) {
    fs::create_dir_all(path.parent().unwrap()).unwrap();
    fs::write(path, text).unwrap();
}

const HOURS: &str = "---\nname: Office hours\ndescription: When the office is open\n---\n\n# Hours\nMonday to Friday.\n";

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

    assert!(matches!(error, SkillFilesError::Twice { id, .. } if id == "vat-rules"));
}

#[test]
fn a_doc_in_a_nested_folder_takes_its_id_from_its_path() {
    let dir = tempfile::tempdir().unwrap();
    let company = dir.path().join("skills");
    write(&company.join("company/hours.md"), HOURS);
    write(&company.join("machine/finding/year.md"), "# Year\n");
    write(&company.join("machine/notes.txt"), "not a doc\n");

    let files = SkillFiles::load(&dir.path().join("hub"), &company).unwrap();

    let hours = files.get("company-hours").unwrap();
    assert_eq!(hours.name, "Office hours");
    assert_eq!(hours.description, "When the office is open");
    assert_eq!(hours.text, "# Hours\nMonday to Friday.");
    assert_eq!(hours.files, [SkillFile::text("SKILL.md", HOURS)]);
    let year = files.get("machine-finding-year").unwrap();
    assert_eq!(year.name, "machine-finding-year");
}

#[test]
fn a_folders_own_doc_is_its_index_md_and_takes_the_folders_id() {
    let dir = tempfile::tempdir().unwrap();
    let company = dir.path().join("skills");
    write(&company.join("service/index.md"), "# Service\n");
    write(&company.join("service/parts.md"), "# Parts\n");

    let files = SkillFiles::load(&dir.path().join("hub"), &company).unwrap();

    assert_eq!(files.get("service").unwrap().text, "# Service");
    assert_eq!(files.get("service-parts").unwrap().text, "# Parts");
}

#[test]
fn two_docs_with_the_same_id_are_refused_and_the_error_names_both_paths() {
    let dir = tempfile::tempdir().unwrap();
    let company = dir.path().join("skills");
    write(&company.join("company/hours.md"), "a");
    write(&company.join("company-hours/SKILL.md"), "b");

    let error = SkillFiles::load(&dir.path().join("hub"), &company).unwrap_err();

    assert!(matches!(&error, SkillFilesError::Twice { id, .. } if id == "company-hours"));
    let message = error.to_string();
    assert!(message.contains("company/hours.md"), "{message}");
    assert!(message.contains("company-hours/SKILL.md"), "{message}");
}

#[test]
fn a_readme_for_people_is_not_read_as_a_doc_even_with_a_head_that_is_not_yaml() {
    let dir = tempfile::tempdir().unwrap();
    let company = dir.path().join("skills");
    write(&company.join("README.md"), "---\nnot: [yaml\n---\ntext\n");
    write(&company.join("company/hours.md"), HOURS);

    let files = SkillFiles::load(&dir.path().join("hub"), &company).unwrap();

    assert_eq!(files.get("company-hours").unwrap().name, "Office hours");
}

#[test]
fn a_skill_folder_nested_in_a_tree_folder_keeps_its_supporting_files() {
    let dir = tempfile::tempdir().unwrap();
    let company = dir.path().join("skills");
    write(&company.join("tax/vat/SKILL.md"), VAT);
    write(&company.join("tax/vat/scripts/calc.py"), "print(1)\n");

    let files = SkillFiles::load(&dir.path().join("hub"), &company).unwrap();

    let vat = files.get("tax-vat").unwrap();
    assert_eq!(
        vat.files,
        [
            SkillFile::text("SKILL.md", VAT),
            SkillFile::text("scripts/calc.py", "print(1)\n"),
        ]
    );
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

#[test]
fn the_company_docs_are_in_docs_when_that_folder_exists_else_in_skills() {
    let dir = tempfile::tempdir().unwrap();
    let neither = dir.path().join("neither");
    let only_skills = dir.path().join("only_skills");
    let only_docs = dir.path().join("only_docs");
    let both = dir.path().join("both");
    fs::create_dir_all(&neither).unwrap();
    fs::create_dir_all(only_skills.join("skills")).unwrap();
    fs::create_dir_all(only_docs.join("docs")).unwrap();
    fs::create_dir_all(both.join("skills")).unwrap();
    fs::create_dir_all(both.join("docs")).unwrap();

    assert_eq!(SkillFiles::company_dir(&neither), neither.join("skills"));
    assert_eq!(
        SkillFiles::company_dir(&only_skills),
        only_skills.join("skills")
    );
    assert_eq!(SkillFiles::company_dir(&only_docs), only_docs.join("docs"));
    assert_eq!(SkillFiles::company_dir(&both), both.join("docs"));
}
