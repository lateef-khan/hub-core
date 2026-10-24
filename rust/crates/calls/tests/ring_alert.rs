mod support;

use calls::ring_alert::RingAlert;
use goto::models::Call;
use serde_json::Value;
use support::{
    BOT_TOKEN, Reply, SERVICE_TOKEN, desk, desk_in_inbox, goto_replaying, ok, replaying, requests,
    ringing_call, staff, users,
};
use wiremock::MockServer;

const ACCOUNT: &str = "/api/v1/accounts/2";

/// A ring alert over a Chatwoot and a GoTo that play recorded answers. In Chatwoot the number
/// +1 201-555-0123 is contact 1's, whose open conversation 1 in the Phone inbox is given to
/// team `service`, and Dana is Chatwoot user 3.
async fn alert(
    chatwoot: Vec<Reply>,
    fallback_team: Option<u64>,
) -> (RingAlert, MockServer, MockServer) {
    let chatwoot = replaying(chatwoot).await;
    let (goto_server, goto) = goto_replaying(users()).await;
    let alert = RingAlert::new(desk(&chatwoot), staff(&goto, &chatwoot), fallback_team);
    (alert, chatwoot, goto_server)
}

fn note_content(seen: &[support::Seen]) -> String {
    let body: Value = serde_json::from_str(&seen.last().unwrap().body).unwrap();
    body["content"].as_str().unwrap().to_owned()
}

fn with_line(mut call: Call, line: &str) -> Call {
    call.lines[0].line_id = line.to_owned();
    call
}

#[tokio::test]
async fn a_ring_posts_one_note_that_mentions_whose_line_it_is() {
    let (alert, chatwoot, _goto) = alert(
        vec![
            ok("ring_contacts_found"),
            ok("ring_contact_conversations"),
            ok("agents"),
            ok("message_created"),
        ],
        None,
    )
    .await;

    alert.on_call(&ringing_call()).await.unwrap();
    alert.on_call(&ringing_call()).await.unwrap();

    let seen = requests(&chatwoot).await;
    assert_eq!(
        seen.iter()
            .map(|seen| format!(
                "{} {} {}",
                seen.method,
                seen.url,
                seen.token.as_deref().unwrap()
            ))
            .collect::<Vec<_>>(),
        [
            format!("GET {ACCOUNT}/contacts/search?q=%2B12015550123 {SERVICE_TOKEN}"),
            format!("GET {ACCOUNT}/contacts/1/conversations {SERVICE_TOKEN}"),
            format!("GET {ACCOUNT}/agents {SERVICE_TOKEN}"),
            format!("POST {ACCOUNT}/conversations/1/messages {BOT_TOKEN}"),
        ]
    );
    let body: Value = serde_json::from_str(&seen[3].body).unwrap();
    assert_eq!(
        body["content"],
        "📞 +1 201-555-0123 is calling now — code 1. [@Dana Test](mention://user/3/Dana%20Test)"
    );
    assert_eq!(body["private"], true);
}

#[tokio::test]
async fn a_line_no_member_of_staff_owns_mentions_the_conversations_team() {
    let (alert, chatwoot, _goto) = alert(
        vec![
            ok("ring_contacts_found"),
            ok("ring_contact_conversations"),
            ok("message_created"),
        ],
        None,
    )
    .await;

    alert
        .on_call(&with_line(ringing_call(), "not-a-line"))
        .await
        .unwrap();

    assert_eq!(
        note_content(&requests(&chatwoot).await),
        "📞 +1 201-555-0123 is calling now — code 1. [@service](mention://team/1/service)"
    );
}

#[tokio::test]
async fn with_no_team_either_the_fallback_team_is_mentioned() {
    let (alert, chatwoot, _goto) = alert(
        vec![
            ok("ring_contacts_found"),
            ok("ring_contact_conversations_no_team"),
            ok("ring_teams"),
            ok("message_created"),
        ],
        Some(2),
    )
    .await;

    alert
        .on_call(&with_line(ringing_call(), "not-a-line"))
        .await
        .unwrap();

    let seen = requests(&chatwoot).await;
    assert_eq!(
        note_content(&seen),
        "📞 +1 201-555-0123 is calling now — code 1. [@probe repairs](mention://team/2/probe%20repairs)"
    );
    assert_eq!(
        (seen[2].token.as_deref(), seen[3].token.as_deref()),
        (Some(SERVICE_TOKEN), Some(BOT_TOKEN))
    );
}

#[tokio::test]
async fn a_line_with_no_owner_gets_the_note_with_no_mention() {
    let (alert, chatwoot, _goto) = alert(
        vec![
            ok("ring_contacts_found"),
            ok("ring_contact_conversations_no_team"),
            ok("message_created"),
        ],
        None,
    )
    .await;

    alert
        .on_call(&with_line(ringing_call(), "not-a-line"))
        .await
        .unwrap();

    assert_eq!(
        note_content(&requests(&chatwoot).await),
        "📞 +1 201-555-0123 is calling now — code 1."
    );
}

#[tokio::test]
async fn an_owner_who_is_no_member_of_the_account_gets_the_note_with_no_mention() {
    let only_the_admin = {
        let agents: Vec<Value> =
            serde_json::from_str::<Vec<Value>>(&support::fixture("agents")).unwrap()[..1].to_vec();
        support::text(&serde_json::to_string(&agents).unwrap())
    };
    let (alert, chatwoot, _goto) = alert(
        vec![
            ok("ring_contacts_found"),
            ok("ring_contact_conversations_no_team"),
            only_the_admin,
            ok("message_created"),
        ],
        None,
    )
    .await;

    alert.on_call(&ringing_call()).await.unwrap();

    assert_eq!(
        note_content(&requests(&chatwoot).await),
        "📞 +1 201-555-0123 is calling now — code 1."
    );
}

#[tokio::test]
async fn staff_placing_the_call_are_told() {
    let (alert, chatwoot, _goto) = alert(
        vec![
            ok("ring_contacts_found"),
            ok("ring_contact_conversations"),
            ok("agents"),
            ok("message_created"),
        ],
        None,
    )
    .await;
    let mut call = ringing_call();
    call.outbound = true;
    call.lines[0].status = "CONNECTED".into();

    alert.on_call(&call).await.unwrap();

    assert_eq!(
        note_content(&requests(&chatwoot).await),
        "📞 Calling +1 201-555-0123 now — code 1. [@Dana Test](mention://user/3/Dana%20Test)"
    );
}

#[tokio::test]
async fn an_inbound_line_that_is_not_ringing_is_not_told_about() {
    for status in ["CONNECTED", "DISCONNECTING", "ANYTHING_ELSE"] {
        let (alert, chatwoot, _goto) = alert(vec![ok("ring_contacts_found")], None).await;
        let mut call = ringing_call();
        call.lines[0].status = status.into();

        alert.on_call(&call).await.unwrap();

        assert!(requests(&chatwoot).await.is_empty(), "{status}");
    }
}

// The same contact may have an open web chat in another inbox; only the Phone inbox's
// conversation is rung into.
#[tokio::test]
async fn an_open_conversation_in_another_inbox_is_not_rung_into() {
    let chatwoot = replaying(vec![
        ok("ring_contacts_found"),
        ok("ring_contact_conversations"),
    ])
    .await;
    let (goto_server, goto) = goto_replaying(users()).await;
    let alert = RingAlert::new(desk_in_inbox(&chatwoot, 5), staff(&goto, &chatwoot), None);
    let _keep = goto_server;

    alert.on_call(&ringing_call()).await.unwrap();

    let methods: Vec<String> = requests(&chatwoot)
        .await
        .into_iter()
        .map(|seen| seen.method)
        .collect();
    assert_eq!(methods, ["GET", "GET"]);
}

#[tokio::test]
async fn a_caller_who_never_asked_for_a_person_gets_no_note() {
    let (alert, chatwoot, _goto) = alert(vec![ok("contacts_none")], None).await;

    alert.on_call(&ringing_call()).await.unwrap();
    alert.on_call(&ringing_call()).await.unwrap();

    let seen = requests(&chatwoot).await;
    assert_eq!(seen.len(), 1);
    assert_eq!(seen[0].method, "GET");
}

#[tokio::test]
async fn a_line_is_told_again_when_the_note_could_not_be_posted() {
    let (alert, chatwoot, _goto) = alert(
        vec![
            ok("ring_contacts_found"),
            ok("ring_contact_conversations_no_team"),
            support::status(403),
            ok("ring_contacts_found"),
            ok("ring_contact_conversations_no_team"),
            ok("message_created"),
        ],
        None,
    )
    .await;
    let call = with_line(ringing_call(), "not-a-line");

    assert!(alert.on_call(&call).await.is_err());
    alert.on_call(&call).await.unwrap();

    let posts = requests(&chatwoot)
        .await
        .iter()
        .filter(|seen| seen.method == "POST")
        .count();
    assert_eq!(posts, 2);
}
