//! Isolated G5.1 experiment. Only the fresh input copy is modified.
//! One serial root turn per worker. Never feed model text back as instructions.
use codex_protocol::models::ResponseItem;
use codex_protocol::models::input_text;
use serde::Deserialize;
use std::collections::BTreeSet;
use std::net::Ipv4Addr;
use std::sync::LazyLock;
use std::time::Duration;
use tokio::io::AsyncReadExt;
use tokio::io::AsyncWriteExt;
use tokio::net::TcpStream;

const FLAG: &str = "CODEX_LAB_G51";
const HOLD: &str = "G51_unverified state=hold authorization=none";
pub(crate) fn enabled() -> bool {
    std::env::var_os(FLAG).is_some()
}
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct View { anchor: String, text: String }
#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
struct Reply { thread: String, turn: String, call: String, views: Vec<View> }

fn message(text: String) -> ResponseItem {
    ResponseItem::Message {
        encrypted_content: None, status: None, id: None,
        role: "developer".to_string(), content: vec![input_text(text)], phase: None,
        internal_chat_message_metadata_passthrough: None,
    }
}
fn output_id(item: &ResponseItem) -> Option<&str> {
    match item {
        ResponseItem::FunctionCallOutput { call_id, .. } => call_id.as_deref(),
        _ => None,
    }
}
async fn query(thread: &str, turn: &str, call: &str, queue: Option<&str>) -> Option<Reply> {
    let cfg = std::env::var(FLAG).ok()?;
    let (port, ticket) = cfg.split_once(':')?;
    let port = port.parse::<u16>().ok()?;
    if port < 1024 || ticket.len() != 48 || !ticket.bytes().all(|c| c.is_ascii_hexdigit()) { return None; }
    let request = serde_json::json!({"ticket":ticket,"thread":thread,"turn":turn,"call":call,"queue":queue});
    let mut socket = TcpStream::connect((Ipv4Addr::LOCALHOST, port)).await.ok()?;
    let mut bytes = serde_json::to_vec(&request).ok()?;
    bytes.push(b'\n');
    socket.write_all(&bytes).await.ok()?;
    let mut buf = Vec::new();
    socket.take(8193).read_to_end(&mut buf).await.ok()?;
    if buf.len()>8192 {return None;}
    let result: Reply = serde_json::from_slice(&buf).ok()?;
    (result.thread==thread && result.turn==turn && result.call==call && result.views.len()<=8).then_some(result)
}

fn plan(items: &[ResponseItem], reply: Reply) -> Option<Vec<(usize,String)>> {
    // Validate typed data only. No arbitrary repository content can become developer text.
    static FORMAT: LazyLock<regex_lite::Regex> = LazyLock::new(|| regex_lite::Regex::new(
        r"^G51_v[1-9][0-9]* supersedes=v[0-9]+ scope=([A-Za-z0-9_-]+) state=[a-z_]+ offer=[a-z_]+@([0-9a-f]{12}|none) proof=[0-9a-f]{16} sources=[A-Za-z0-9._-]+@[0-9a-f]{10}(,[A-Za-z0-9._-]+@[0-9a-f]{10})* authorization=none$"
    ).expect("constant G receipt format"));
    let mut scopes=BTreeSet::new();
    let mut actions=Vec::new();
    for v in reply.views {
        if v.text.len()>500 {return None;}
        let captures=FORMAT.captures(&v.text)?;
        if !scopes.insert(captures.get(1)?.as_str().to_owned()) {return None;}
        let slot=items.iter().rposition(|x|output_id(x)==Some(v.anchor.as_str()))?;
        actions.push((slot+1,v.text));
    }
    actions.sort_by_key(|r| r.0);
    Some(actions)
}

pub(crate) async fn project(items: &mut Vec<ResponseItem>, thread: &str, turn: &str) {
    // Scope the bridge to a completed CLI tool, never infer success from its presence.
    let Some((call,output)) = items.iter().rev().find_map(|item| match item {
        ResponseItem::FunctionCallOutput {call_id:Some(id),output,..} => Some((id,output)),
        _ => None,
    }) else {return;};
    let is_queue=items.iter().rev().any(|item| match item {
        ResponseItem::FunctionCall {call_id,name,arguments,..} if call_id==call && name=="exec_command" =>
            serde_json::from_str::<serde_json::Value>(arguments).ok()
                .is_some_and(|a| a.get("cmd").and_then(|v|v.as_str())==Some("/bin/cat TASK_QUEUE.md")),
        _ => false,
    });
    let queue=if is_queue {
        output.text_content().and_then(|v|v.split_once("Output:\n")).map(|(_,tail)|tail.trim())
            .filter(|v| !v.is_empty() && v.len()<=64 && v.bytes().all(|b|b.is_ascii_alphanumeric() || b==b'-'))
    } else {None};
    let result=tokio::time::timeout(Duration::from_secs(3),query(thread,turn,call,queue)).await
        .ok().flatten().and_then(|r|plan(items,r));
    if let Some(actions)=result {
        // Anchor unchanged evidence at the same output to preserve its position across requests.
        for (slot,text) in actions.into_iter().rev() {items.insert(slot,message(text));}
    } else {
        items.push(message(HOLD.to_owned()));
    }
}
