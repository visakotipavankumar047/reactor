#![cfg_attr(target_os = "windows", windows_subsystem = "windows")]

use std::sync::mpsc::{self, Receiver};
use std::time::Duration;

use rune::tok::motion;
use rune::{AppSpec, Color, Cx, El, TextStyle, Tx, Waker, col, el, row, text};
use serde::Deserialize;

const BG: u32 = 0x10171c;
const PANEL: u32 = 0x182228;
const LINE: u32 = 0x34434b;
const INK: u32 = 0xedf4f5;
const MUTED: u32 = 0x99afb8;
const ACCENT: u32 = 0x74ddcd;
const RELEASES: &str = "https://github.com/visakotipavankumar047/reactor/releases/latest";
const API: &str = "https://api.github.com/repos/visakotipavankumar047/reactor/releases/latest";

#[derive(Clone, PartialEq)]
enum Update {
    Checking,
    Current,
    Available(String),
    Unavailable,
}

struct State {
    version: String,
    update: Update,
    updates: Option<Receiver<Update>>,
}

fn init() -> State {
    State {
        version: std::env::var("REACTOR_VERSION")
            .unwrap_or_else(|_| env!("CARGO_PKG_VERSION").into()),
        update: Update::Checking,
        updates: None,
    }
}

#[derive(Deserialize)]
struct Release {
    tag_name: String,
    draft: bool,
    prerelease: bool,
}

fn version(value: &str) -> Option<[u64; 3]> {
    let mut parts = value.trim_start_matches('v').split('.');
    let result = [
        parts.next()?.parse().ok()?,
        parts.next()?.parse().ok()?,
        parts.next()?.parse().ok()?,
    ];
    parts.next().is_none().then_some(result)
}

fn check(client: &reqwest::blocking::Client, installed: &str) -> Update {
    let result = client
        .get(API)
        .send()
        .and_then(|res| res.error_for_status())
        .and_then(|res| res.json::<Release>());
    match result {
        Ok(release) if !release.draft && !release.prerelease => {
            match (version(&release.tag_name), version(installed)) {
                (Some(latest), Some(current)) if latest > current => {
                    Update::Available(release.tag_name)
                }
                (Some(_), Some(_)) => Update::Current,
                _ => Update::Unavailable,
            }
        }
        _ => Update::Unavailable,
    }
}

fn setup(state: &mut State, wake: Waker) {
    let (sender, receiver) = mpsc::channel();
    state.updates = Some(receiver);
    let installed = state.version.clone();
    std::thread::spawn(move || {
        let client = reqwest::blocking::Client::builder()
            .user_agent("REACTOR-desktop")
            .timeout(Duration::from_secs(8))
            .build();
        loop {
            let update = match &client {
                Ok(client) => check(client, &installed),
                Err(_) => Update::Unavailable,
            };
            if sender.send(update).is_err() {
                break;
            }
            wake();
            std::thread::sleep(Duration::from_secs(30 * 60));
        }
    });
}

fn poll(state: &mut State, _: f64, _: &mut Tx) -> bool {
    if let Some(receiver) = &state.updates {
        if let Ok(update) = receiver.try_recv() {
            if state.update != update {
                state.update = update;
                return true;
            }
        }
    }
    false
}

fn label(value: impl Into<String>, size: f32, weight: f32, color: u32) -> El {
    let value: String = value.into();
    text(value)
        .font(TextStyle::new(size, weight))
        .color(Color::srgb(color))
}

fn workspace(index: i32, title: &'static str, description: &'static str) -> El {
    row()
        .key(format!("workspace-{index}"))
        .role("button")
        .label(title)
        .focusable(true)
        .center_y()
        .gap(14.0)
        .h(70.0)
        .px(18.0)
        .radius(10.0)
        .fill(Color::srgb(PANEL))
        .hover(Color::srgb_u8(31, 45, 53))
        .border(1.0, Color::srgb(LINE))
        .motion(motion::SNAPPY)
        .child(
            col()
                .grow(1.0)
                .gap(5.0)
                .child(label(title, 15.0, 600.0, INK))
                .child(label(description, 12.0, 400.0, MUTED)),
        )
        .child(label("↗", 18.0, 500.0, ACCENT))
        .on_press(move |_: &mut State| std::process::exit(20 + index))
}

fn action(label_text: &'static str) -> El {
    row()
        .key(label_text)
        .role("button")
        .label(label_text)
        .focusable(true)
        .h(36.0)
        .px(14.0)
        .center()
        .radius(8.0)
        .fill(Color::srgb(ACCENT))
        .hover(Color::srgb_u8(164, 245, 231))
        .motion(motion::SNAPPY)
        .child(label(label_text, 12.0, 650.0, BG))
}

fn view(state: &State, _: &mut Cx<State>) -> El {
    let status = match &state.update {
        Update::Checking => "Checking for updates…".to_owned(),
        Update::Current => "Up to date".to_owned(),
        Update::Available(tag) => format!("New update arrived · {tag}"),
        Update::Unavailable => "Update check unavailable".to_owned(),
    };
    let mut release = row()
        .w_full()
        .center_y()
        .gap(12.0)
        .child(label(
            format!("Installed v{}", state.version),
            12.0,
            500.0,
            MUTED,
        ))
        .child(el().grow(1.0))
        .child(label(
            status,
            12.0,
            500.0,
            if matches!(state.update, Update::Available(_)) {
                ACCENT
            } else {
                MUTED
            },
        ));
    if matches!(state.update, Update::Available(_)) {
        release = release.child(
            action("View update").on_press(|_: &mut State, tx: &mut Tx| {
                let _ = tx.open_url(RELEASES);
            }),
        );
    }
    col().w_full().h_full().fill(Color::srgb(BG)).padding(30.0).gap(18.0)
        .child(row().center_y().gap(12.0)
            .child(el().size(12.0, 12.0).radius(6.0).fill(Color::srgb(ACCENT)))
            .child(label("REACTOR", 18.0, 700.0, INK))
            .child(el().grow(1.0))
            .child(label("Research workbench", 12.0, 500.0, MUTED)))
        .child(col().w_full().radius(14.0).fill(Color::srgb(PANEL)).border(1.0, Color::srgb(LINE)).padding(24.0).gap(12.0)
            .child(label("Fuel testing laboratory", 32.0, 650.0, INK))
            .child(label("Inspect samples, expand virtual heating and boiling runs, and record laboratory observations.", 14.0, 400.0, MUTED).w_full().wrap())
            .child(row().center_y().gap(16.0)
                .child(action("Open fuel laboratory").on_press(|_: &mut State| std::process::exit(24)))
                .child(label("Virtual mixing, heating and phase change", 12.0, 400.0, MUTED))))
        .child(label("Research instruments", 16.0, 600.0, INK))
        .child(row().gap(12.0)
            .child(col().grow(1.0).gap(10.0)
                .child(workspace(1, "Chemical explorer", "PubChem reference data"))
                .child(workspace(3, "Scientific calculator", "Units and mass balance"))
                .child(workspace(5, "AI predictions", "ESOL property estimates")))
            .child(col().grow(1.0).gap(10.0)
                .child(workspace(2, "Molecular 3D viewer", "Interactive geometry"))
                .child(workspace(6, "Model evaluation", "Model evidence and metrics"))
                .child(workspace(7, "Run history", "Saved laboratory records"))))
        .child(row().center_y().gap(12.0)
            .child(action("Open dashboard").on_press(|_: &mut State| std::process::exit(20)))
            .child(label("Open the full instrument workspace", 12.0, 400.0, MUTED)))
        .child(el().grow(1.0))
        .child(el().w_full().h(1.0).fill(Color::srgb(LINE)))
        .child(release)
}

fn main() {
    rune::run(AppSpec {
        min_size: Some((850.0, 680.0)),
        setup: Some(setup),
        poll: Some(poll),
        ..AppSpec::new("REACTOR · Research workbench", (980.0, 740.0), init, view)
    });
}
