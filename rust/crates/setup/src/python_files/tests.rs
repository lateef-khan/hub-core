use std::fs;

use super::*;

fn write(folder: &Path, name: &str, code: &str) {
    fs::create_dir_all(folder).unwrap();
    fs::write(folder.join(name), code).unwrap();
}

#[test]
fn tools_come_from_both_folders_and_filters_from_the_hub_folder() {
    let dir = tempfile::tempdir().unwrap();
    let hub = dir.path().join("hub");
    let company = dir.path().join("company");
    write(&hub.join("tools"), "phone_call.py", "class Tools: pass\n");
    write(&hub.join("tools"), "README.md", "not python\n");
    write(
        &hub.join("filters"),
        "model_tools.py",
        "class Filter: pass\n",
    );
    write(&company, "parse_serial.py", "class Tools: pass\n");

    let files = PythonFiles::load(&hub, Some(&company), None).unwrap();

    let ids: Vec<_> = files.tools.iter().map(|tool| tool.id.as_str()).collect();
    assert_eq!(ids, ["parse_serial", "phone_call"]);
    assert_eq!(files.filters[0].id, "model_tools");
    assert_eq!(
        files.tool("phone_call").unwrap().code,
        "class Tools: pass\n"
    );
}

#[test]
fn a_tool_in_both_folders_is_refused() {
    let dir = tempfile::tempdir().unwrap();
    let hub = dir.path().join("hub");
    let company = dir.path().join("company");
    write(&hub.join("tools"), "phone_call.py", "a");
    write(&company, "phone_call.py", "b");

    let error = PythonFiles::load(&hub, Some(&company), None).unwrap_err();

    assert!(matches!(error, PythonFilesError::Twice { id } if id == "phone_call"));
}

#[test]
fn folders_that_are_not_there_hold_nothing() {
    let dir = tempfile::tempdir().unwrap();

    let files = PythonFiles::load(&dir.path().join("hub"), None, None).unwrap();

    assert!(files.tools.is_empty() && files.filters.is_empty());
}

#[test]
fn company_filters_are_read_apart_from_the_hub_filters() {
    let dir = tempfile::tempdir().unwrap();
    let hub = dir.path().join("hub");
    let company = dir.path().join("company_filters");
    write(&hub.join("filters"), "model_tools.py", "a");
    write(&company, "caller_hint.py", "b");

    let files = PythonFiles::load(&hub, None, Some(&company)).unwrap();

    assert_eq!(files.filters.len(), 1);
    assert_eq!(files.filters[0].id, "model_tools");
    assert_eq!(files.company_filter("caller_hint").unwrap().code, "b");
    assert!(files.company_filter("model_tools").is_none());
}

#[test]
fn a_company_filter_named_like_a_hub_filter_is_refused() {
    let dir = tempfile::tempdir().unwrap();
    let hub = dir.path().join("hub");
    let company = dir.path().join("company_filters");
    write(&hub.join("filters"), "model_tools.py", "a");
    write(&company, "model_tools.py", "b");

    let error = PythonFiles::load(&hub, None, Some(&company)).unwrap_err();

    assert!(matches!(error, PythonFilesError::Twice { id } if id == "model_tools"));
}
