//! Tauri shell for ClipForge.
//!
//! Responsibilities:
//!   1. Spawn the `clipforge-server` PyInstaller sidecar at startup (non-blocking).
//!   2. Read its first stdout line (`CLIPFORGE_PORT=<n>`) to learn the port.
//!   3. Expose that as `get_api_url` so the webview knows where FastAPI lives.
//!      The command awaits the port (up to 60s) because PyInstaller --onefile
//!      can take a while to self-extract on first launch.
//!   4. Kill the sidecar cleanly on app exit.

use std::sync::Arc;
use std::time::Duration;

use once_cell::sync::OnceCell;
use tauri::async_runtime;
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;
use tokio::sync::{watch, Mutex};

// Populated once the sidecar prints its port. `None` means "not yet known".
static API_URL: OnceCell<watch::Receiver<Option<String>>> = OnceCell::new();

// Secret storage in the macOS Keychain. The frontend persists provider API
// keys here (service = bundle id, account = the key name) and re-pushes them to
// the in-memory Python sidecar on startup via POST /settings, so the user only
// enters a key once.
const KEYCHAIN_SERVICE: &str = "com.clipforge.app";

#[tauri::command]
fn get_secret(key: String) -> Result<Option<String>, String> {
    let entry = keyring::Entry::new(KEYCHAIN_SERVICE, &key).map_err(|e| e.to_string())?;
    match entry.get_password() {
        Ok(v) => Ok(Some(v)),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(e) => Err(e.to_string()),
    }
}

#[tauri::command]
fn set_secret(key: String, value: String) -> Result<(), String> {
    let entry = keyring::Entry::new(KEYCHAIN_SERVICE, &key).map_err(|e| e.to_string())?;
    entry.set_password(&value).map_err(|e| e.to_string())
}

#[tauri::command]
fn delete_secret(key: String) -> Result<(), String> {
    let entry = keyring::Entry::new(KEYCHAIN_SERVICE, &key).map_err(|e| e.to_string())?;
    match entry.delete_credential() {
        Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
        Err(e) => Err(e.to_string()),
    }
}

#[tauri::command]
async fn get_api_url() -> Result<String, String> {
    let base = API_URL
        .get()
        .ok_or_else(|| "sidecar not initialized".to_string())?;
    // Fast path — already populated.
    if let Some(url) = base.borrow().clone() {
        return Ok(url);
    }
    // Wait for the first update (or timeout). 60s covers PyInstaller cold start.
    let mut rx = base.clone();
    tokio::time::timeout(Duration::from_secs(60), async move {
        while rx.changed().await.is_ok() {
            if let Some(url) = rx.borrow().clone() {
                return Ok(url);
            }
        }
        Err("sidecar channel closed before emitting port".to_string())
    })
    .await
    .map_err(|_| "timed out waiting for sidecar port (60s)".to_string())?
}

fn spawn_sidecar(app: &tauri::AppHandle) -> Result<CommandChild, String> {
    let (tx, rx) = watch::channel::<Option<String>>(None);
    // Register the receiver globally so `get_api_url` can await it.
    // If already set (shouldn't happen but be defensive), just drop the new one.
    let _ = API_URL.set(rx);

    let sidecar = app
        .shell()
        .sidecar("clipforge-server")
        .map_err(|e| format!("sidecar lookup failed: {e}"))?
        .args(["--port", "0"]);

    let (mut events, child) = sidecar
        .spawn()
        .map_err(|e| format!("failed to spawn sidecar: {e}"))?;

    async_runtime::spawn(async move {
        let mut port_sent = false;
        while let Some(event) = events.recv().await {
            match event {
                CommandEvent::Stdout(bytes) => {
                    let line = String::from_utf8_lossy(&bytes);
                    let s = line.trim();
                    eprintln!("[sidecar/out] {s}");
                    if !port_sent {
                        if let Some(rest) = s.strip_prefix("CLIPFORGE_PORT=") {
                            if let Ok(port) = rest.trim().parse::<u16>() {
                                let url = format!("http://127.0.0.1:{port}");
                                if tx.send(Some(url)).is_ok() {
                                    port_sent = true;
                                }
                            }
                        }
                    }
                }
                CommandEvent::Stderr(bytes) => {
                    eprintln!("[sidecar/err] {}", String::from_utf8_lossy(&bytes));
                }
                CommandEvent::Terminated(payload) => {
                    eprintln!("[sidecar] terminated: {:?}", payload);
                    break;
                }
                _ => {}
            }
        }
    });

    Ok(child)
}

pub fn run() {
    // Keep a handle to the sidecar so it gets killed on app exit.
    let sidecar_handle: Arc<Mutex<Option<CommandChild>>> = Arc::new(Mutex::new(None));

    let setup_handle = sidecar_handle.clone();
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_fs::init())
        .setup(move |app| {
            let handle = app.handle().clone();
            match spawn_sidecar(&handle) {
                Ok(child) => {
                    let setup_handle = setup_handle.clone();
                    async_runtime::spawn(async move {
                        *setup_handle.lock().await = Some(child);
                    });
                }
                Err(e) => {
                    eprintln!("[clipforge] sidecar failed to start: {e}");
                }
            }
            Ok(())
        })
        .on_window_event({
            let sidecar_handle = sidecar_handle.clone();
            move |_window, event| {
                if let tauri::WindowEvent::Destroyed = event {
                    let sidecar_handle = sidecar_handle.clone();
                    async_runtime::spawn(async move {
                        if let Some(child) = sidecar_handle.lock().await.take() {
                            let _ = child.kill();
                        }
                    });
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            get_api_url,
            get_secret,
            set_secret,
            delete_secret
        ])
        .run(tauri::generate_context!())
        .expect("error while running ClipForge");
}
