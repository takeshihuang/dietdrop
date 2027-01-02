use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::fs;
use std::io::{BufRead, BufReader, Read};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use tauri::{Emitter, Manager};

const NO_PYTHON: &str = "PYTHON_MISSING";

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
struct AppConfig {
    watch: String,
    outbox: String,
    obsidian_inbox: String,
    #[serde(default)]
    lang: String,
    #[serde(default)]
    model: String,
    #[serde(default = "default_true")]
    summarize: bool,
    /// 音訊檔留幾天；0 是不整理
    #[serde(default = "default_clean_days")]
    clean_days: u32,
}

fn default_clean_days() -> u32 {
    30
}

fn default_true() -> bool {
    true
}

/// 不放「文件」：那裡會跳權限視窗，AI 工具也可能被擋，還可能被 iCloud 搬上雲端。
fn default_config(home: &str) -> AppConfig {
    AppConfig {
        watch: format!("{home}/DietDrop/watch"),
        outbox: format!("{home}/DietDrop/outbox"),
        obsidian_inbox: String::new(),
        lang: String::new(),
        model: String::new(),
        summarize: true,
        clean_days: default_clean_days(),
    }
}

fn support_dir(home: &str) -> PathBuf {
    PathBuf::from(home)
        .join("Library")
        .join("Application Support")
        .join("DietDrop")
}

fn config_path(home: &str) -> PathBuf {
    support_dir(home).join("config.json")
}

/// App 以前叫 Markdown Inbox；還沒有新設定時沿用舊的，資料夾才不會跑掉。
fn readable_config_path(home: &str) -> Option<PathBuf> {
    let legacy = PathBuf::from(home).join("Library/Application Support/Markdown Inbox/config.json");
    [config_path(home), legacy]
        .into_iter()
        .find(|path| path.exists())
}

fn current_home() -> Result<String, String> {
    std::env::var("HOME").map_err(|_| "Unable to resolve user home directory".to_string())
}

fn escape_applescript_string(value: &str) -> String {
    value.replace('\\', "\\\\").replace('"', "\\\"")
}

fn managed_python(home: &str) -> PathBuf {
    support_dir(home).join("venv/bin/python3")
}

/// 正式版只用 App 自己的環境：使用者原本的 Python 版本和套件五花八門，缺一個就會轉檔失敗。
/// 開發模式才借用開發者電腦上的 Python。
fn find_python(home: &str) -> Option<PathBuf> {
    let managed = managed_python(home);
    if managed.exists() {
        return Some(managed);
    }
    #[cfg(debug_assertions)]
    return ["3.14", "3.13", "3.12", "3.11"]
        .iter()
        .map(|version| {
            PathBuf::from(format!(
                "/Library/Frameworks/Python.framework/Versions/{version}/bin/python3"
            ))
        })
        .chain([PathBuf::from("/opt/homebrew/bin/python3")])
        .find(|python| python.exists() && has_markitdown(python));
    #[cfg(not(debug_assertions))]
    None
}

#[cfg(debug_assertions)]
fn has_markitdown(python: &Path) -> bool {
    Command::new(python)
        .args([
            "-c",
            "import importlib.util, sys; sys.exit(importlib.util.find_spec('markitdown') is None)",
        ])
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status()
        .map(|status| status.success())
        .unwrap_or(false)
}

/// 打包後用 App 內附的 Python 程式碼；只有開發模式才退回原始碼資料夾。
fn project_root(app: &tauri::AppHandle) -> Result<PathBuf, String> {
    let bundled = app
        .path()
        .resource_dir()
        .ok()
        // App 路徑經過捷徑（例如裝在外接碟）時 Tauri 會拒絕回答，改從執行檔位置推算
        .or_else(|| {
            let exe = std::env::current_exe().ok()?.canonicalize().ok()?;
            Some(exe.parent()?.parent()?.join("Resources"))
        })
        .map(|dir| dir.join("python")) // 不能直接放 dietdrop：編譯時會和執行檔同名
        .filter(|dir| dir.join("dietdrop").is_dir());
    #[cfg(debug_assertions)]
    let bundled = bundled.or_else(|| {
        Path::new(env!("CARGO_MANIFEST_DIR"))
            .parent()
            .map(Path::to_path_buf)
    });
    bundled.ok_or_else(|| "App files are missing; reinstall DietDrop".to_string())
}

fn run_python_cli(app: &tauri::AppHandle, args: &[&str]) -> Result<Value, String> {
    let home = current_home()?;
    let python = find_python(&home).ok_or(NO_PYTHON)?;
    let root = project_root(app)?;
    let mut command = Command::new(python);
    command
        .arg("-m")
        .arg("dietdrop.cli")
        .args(args)
        .current_dir(&root)
        .env("PYTHONPATH", &root)
        // 在 App 裡寫快取檔會破壞簽章
        .env("PYTHONDONTWRITEBYTECODE", "1")
        .env("PYTHONIOENCODING", "utf-8");
    let lang = load_config()?.lang;
    if !lang.is_empty() {
        command.env("DIETDROP_LANG", lang);
    }
    let (success, stdout, stderr) = run_with_progress(app, command)?;
    if !success {
        return Err(error_message(&stdout, &stderr));
    }
    serde_json::from_str(stdout.trim())
        .map_err(|error| format!("Unable to parse Python output: {error}\n{}", stdout.trim()))
}

/// 邊跑邊把 stderr 的進度行轉給介面；其他訊息留著，失敗時才顯示。
fn run_with_progress(
    app: &tauri::AppHandle,
    mut command: Command,
) -> Result<(bool, String, String), String> {
    let mut child = command
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|error| error.to_string())?;
    let stderr = child.stderr.take().ok_or("stderr unavailable")?;
    let handle = app.clone();
    let reader = std::thread::spawn(move || {
        let mut rest = String::new();
        for line in BufReader::new(stderr).lines().map_while(Result::ok) {
            match parse_progress(&line) {
                Some(event) => {
                    let _ = handle.emit("progress", event);
                }
                None => {
                    rest.push_str(&line);
                    rest.push('\n');
                }
            }
        }
        rest
    });
    let mut bytes = Vec::new();
    child
        .stdout
        .take()
        .ok_or("stdout unavailable")?
        .read_to_end(&mut bytes)
        .map_err(|error| error.to_string())?;
    let status = child.wait().map_err(|error| error.to_string())?;
    let rest = reader.join().unwrap_or_default();
    Ok((
        status.success(),
        String::from_utf8_lossy(&bytes).to_string(),
        rest,
    ))
}

fn parse_progress(line: &str) -> Option<Value> {
    line.strip_prefix("PROGRESS ")
        .and_then(|json| serde_json::from_str(json).ok())
}

fn error_message(stdout: &str, stderr: &str) -> String {
    serde_json::from_str::<Value>(stdout.trim())
        .ok()
        .and_then(|value| value["error"].as_str().map(str::to_string))
        .unwrap_or_else(|| format!("{}\n{}", stdout.trim(), stderr.trim()).trim().to_string())
}

// 以下指令都是 async：在背景執行緒跑，轉錄影片時視窗不會卡住

#[tauri::command(async)]
fn expand_inputs(app: tauri::AppHandle, inputs: Vec<String>) -> Result<Value, String> {
    let mut args = vec!["expand", "--"];
    args.extend(inputs.iter().map(String::as_str));
    run_python_cli(&app, &args)
}

#[tauri::command(async)]
fn process_input(app: tauri::AppHandle, input: String) -> Result<Value, String> {
    let config = load_config()?;
    let mut args = vec!["process", "--outbox", &config.outbox];
    if config.summarize {
        args.push("--summary");
    }
    args.extend(["--model", &config.model, "--", &input]);
    run_python_cli(&app, &args)
}

#[tauri::command(async)]
fn environment_status(app: tauri::AppHandle) -> Result<Value, String> {
    run_python_cli(&app, &["environment"])
}

#[tauri::command(async)]
fn install_component(app: tauri::AppHandle, component: String) -> Result<Value, String> {
    let home = current_home()?;
    // Python 套件一律裝進 App 自己的環境；沒有任何 Python 時也要先建立
    if component != "ollama" && !managed_python(&home).exists() || find_python(&home).is_none() {
        let mut command = Command::new("/bin/sh");
        command.arg(project_root(&app)?.join("dietdrop/bootstrap.sh"));
        let (success, stdout, stderr) = run_with_progress(&app, command)?;
        if !success {
            return Err(error_message(&stdout, &stderr));
        }
        // 新環境是空的：從這裡開始 App 只用它，所以基本工具要一起裝
        if component != "base" {
            run_python_cli(&app, &["install-component", "base"])?;
        }
    }
    run_python_cli(&app, &["install-component", &component])
}

#[tauri::command(async)]
fn install_model(app: tauri::AppHandle, model: String) -> Result<Value, String> {
    run_python_cli(&app, &["install-model", "--model", &model])
}

#[tauri::command(async)]
fn ai_tools(app: tauri::AppHandle) -> Result<Value, String> {
    run_python_cli(&app, &["ai-tools"])
}

#[tauri::command(async)]
fn connect_ai(app: tauri::AppHandle, target: String) -> Result<Value, String> {
    run_python_cli(&app, &["connect-ai", &target])
}

#[tauri::command(async)]
fn ask_ai(app: tauri::AppHandle, target: String, prompt: String) -> Result<Value, String> {
    run_python_cli(&app, &["ask-ai", &target, "--", &prompt])
}

#[tauri::command(async)]
fn import_all_to_obsidian(app: tauri::AppHandle) -> Result<Value, String> {
    let config = load_config()?;
    if config.obsidian_inbox.is_empty() {
        return Err("Obsidian folder is not set".to_string());
    }
    run_python_cli(
        &app,
        &[
            "import-all",
            "--outbox",
            &config.outbox,
            "--obsidian-inbox",
            &config.obsidian_inbox,
        ],
    )
}

#[tauri::command(async)]
fn clean_outbox(app: tauri::AppHandle) -> Result<Value, String> {
    run_python_cli(&app, &["clean-outbox", "--outbox", &load_config()?.outbox])
}

#[tauri::command(async)]
fn clean_audio(app: tauri::AppHandle, days: u32) -> Result<Value, String> {
    run_python_cli(&app, &["clean-audio", "--outbox", &load_config()?.outbox, "--days", &days.to_string()])
}

#[tauri::command]
fn load_config() -> Result<AppConfig, String> {
    let home = current_home()?;
    let Some(path) = readable_config_path(&home) else {
        return Ok(default_config(&home));
    };
    let content = fs::read_to_string(path).map_err(|error| error.to_string())?;
    serde_json::from_str(&content).map_err(|error| error.to_string())
}

#[tauri::command]
fn save_config(config: AppConfig) -> Result<(), String> {
    let home = current_home()?;
    let path = config_path(&home);
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|error| error.to_string())?;
    }
    let content = serde_json::to_string_pretty(&config).map_err(|error| error.to_string())?;
    fs::write(path, content).map_err(|error| error.to_string())
}

/// 用 macOS 原生視窗選檔案或資料夾；使用者按取消時回傳空清單。
#[tauri::command(async)]
fn choose_paths(folder: bool, initial: String) -> Result<Vec<String>, String> {
    let start = if Path::new(&initial).is_dir() {
        initial
    } else {
        current_home()?
    };
    let start = escape_applescript_string(&start);
    let script = if folder {
        format!("POSIX path of (choose folder default location POSIX file \"{start}\")")
    } else {
        "set picked to choose file with multiple selections allowed\n\
         set output to \"\"\n\
         repeat with item_ in picked\n\
         set output to output & POSIX path of item_ & linefeed\n\
         end repeat\n\
         return output"
            .to_string()
    };
    let output = Command::new("/usr/bin/osascript")
        .arg("-e")
        .arg(script)
        .output()
        .map_err(|error| error.to_string())?;
    if !output.status.success() {
        let stderr = String::from_utf8_lossy(&output.stderr);
        if stderr.contains("(-128)") {
            return Ok(Vec::new());
        }
        return Err(stderr.trim().to_string());
    }
    Ok(String::from_utf8_lossy(&output.stdout)
        .lines()
        .filter(|line| !line.trim().is_empty())
        .map(|line| {
            if line.len() > 1 {
                line.trim_end_matches('/').to_string()
            } else {
                line.to_string()
            }
        })
        .collect())
}

#[tauri::command]
fn open_path(path: String) -> Result<(), String> {
    let target = PathBuf::from(&path);
    if !target.is_absolute() {
        return Err("Not a local path".to_string());
    }
    fs::create_dir_all(&target).ok(); // 第一次使用時輸出資料夾還不存在
    let output = Command::new("/usr/bin/open")
        .arg(&target)
        .output()
        .map_err(|error| error.to_string())?;
    if output.status.success() {
        Ok(())
    } else {
        Err(String::from_utf8_lossy(&output.stderr).trim().to_string())
    }
}

fn main() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![
            expand_inputs,
            process_input,
            environment_status,
            install_component,
            install_model,
            ai_tools,
            connect_ai,
            ask_ai,
            import_all_to_obsidian,
            clean_outbox,
            clean_audio,
            load_config,
            save_config,
            choose_paths,
            open_path
        ])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn default_config_uses_user_home_and_no_personal_vault() {
        let config = default_config("/Users/example");
        assert_eq!(
            config.outbox,
            "/Users/example/DietDrop/outbox"
        );
        assert_eq!(config.obsidian_inbox, "");
    }

    #[test]
    fn config_path_lives_in_application_support() {
        assert_eq!(
            config_path("/Users/example"),
            PathBuf::from("/Users/example/Library/Application Support/DietDrop/config.json")
        );
    }

    #[test]
    fn old_config_without_new_fields_still_loads() {
        let config: AppConfig =
            serde_json::from_str(r#"{"watch":"/w","outbox":"/o","obsidian_inbox":"/v"}"#).unwrap();
        assert!(config.summarize);
        assert_eq!(config.clean_days, 30);
        assert_eq!(config.obsidian_inbox, "/v");
        assert_eq!(config.lang, "");
    }

    #[test]
    fn old_name_config_is_used_until_a_new_one_exists() {
        let home = std::env::temp_dir().join(format!("dietdrop-test-{}", std::process::id()));
        let root = home.to_str().unwrap();
        assert_eq!(readable_config_path(root), None);
        let old = home.join("Library/Application Support/Markdown Inbox/config.json");
        fs::create_dir_all(old.parent().unwrap()).unwrap();
        fs::write(&old, "{}").unwrap();
        assert_eq!(readable_config_path(root), Some(old));
        let new = config_path(root);
        fs::create_dir_all(new.parent().unwrap()).unwrap();
        fs::write(&new, "{}").unwrap();
        assert_eq!(readable_config_path(root), Some(new));
        fs::remove_dir_all(&home).unwrap();
    }

    #[test]
    fn progress_lines_are_separated_from_errors() {
        assert!(parse_progress(r#"PROGRESS {"message":"x","percent":5}"#).is_some());
        assert!(parse_progress("Traceback").is_none());
        assert_eq!(error_message(r#"{"error":"bad"}"#, "trace"), "bad");
    }
}
