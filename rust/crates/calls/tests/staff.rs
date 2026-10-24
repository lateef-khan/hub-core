mod support;

use calls::CompanyLines;
use support::{
    ACCOUNT_KEY, DANAS_LINE, goto_replaying, lines, ok, replaying, requests, staff, users,
};

#[tokio::test]
async fn a_line_is_matched_to_its_owners_email_through_the_user_key_and_then_to_a_member() {
    let chatwoot = replaying(vec![ok("agents"), ok("agents")]).await;
    let (goto_server, goto) = goto_replaying(users()).await;
    let staff = staff(&goto, &chatwoot);

    let dana = staff.find(DANAS_LINE).await.unwrap().unwrap();
    let sam = staff
        .find("a9770485-8b07-4b04-9086-4238d4484c03")
        .await
        .unwrap()
        .unwrap();
    let nobody = staff.find("not-a-line").await.unwrap();

    assert_eq!((dana.id, dana.name.as_str()), (3, "Dana Test"));
    assert_eq!((sam.id, sam.name.as_str()), (2, "Sam Test"));
    assert_eq!(nobody, None);
    // One read of GoTo answers every line.
    assert_eq!(
        lines(&goto_server).await,
        [
            format!("GET /users/v1/users?accountKey={ACCOUNT_KEY}"),
            format!(
                "GET /admin/rest/v1/accounts/{ACCOUNT_KEY}/users?attributes=key%2Cemail&offset=0&pageSize=1000"
            ),
        ]
    );
    assert!(
        requests(&goto_server)
            .await
            .iter()
            .all(|seen| seen.token.as_deref() == Some("Bearer fake-goto-access-token"))
    );
}

#[tokio::test]
async fn the_email_is_matched_whatever_its_case() {
    let chatwoot = replaying(vec![ok("agents")]).await;
    let admin_users =
        support::fixture("admin_users").replace("dana@example.test", "Dana@Example.TEST");
    let (_goto_server, goto) = goto_replaying(vec![ok("users"), support::text(&admin_users)]).await;

    let dana = staff(&goto, &chatwoot)
        .find(DANAS_LINE)
        .await
        .unwrap()
        .unwrap();

    assert_eq!(dana.id, 3);
}

#[tokio::test]
async fn a_brand_is_the_dial_plan_of_the_line_without_start() {
    let (goto_server, goto) =
        goto_replaying(vec![ok("voice_extensions"), ok("voice_phone_numbers")]).await;
    let lines_of = CompanyLines::new(goto);

    assert_eq!(
        lines_of
            .find_brand("+12025550101")
            .await
            .unwrap()
            .as_deref(),
        Some("First")
    );
    assert_eq!(
        lines_of
            .find_brand("+12025550105")
            .await
            .unwrap()
            .as_deref(),
        Some("Second")
    );
    assert_eq!(lines_of.find_brand("+12025550199").await.unwrap(), None);

    // One read of GoTo answers every line.
    assert_eq!(requests(&goto_server).await.len(), 2);
}
