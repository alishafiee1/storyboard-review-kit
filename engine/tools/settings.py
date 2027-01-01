# -*- coding: utf-8 -*-
"""The page's settings panel: the OpenRouter key (.env), the Downloads watcher (kit-config.json) and the kit version.
The key is only ever written, never sent back to the page: the page learns just whether one is set and where it comes from."""
import json, os, re
import voices
from kitcore import ENGINE, ROOT, write_lines
from flowname import config

ENV = os.path.join(ROOT, ".env")
CFG = os.path.join(ROOT, "kit-config.json")
KEYLINE = re.compile(r"\s*OPENROUTER_API_KEY\s*=")


def watch_enabled():
    """On by default; kit-config.json "watch_downloads": false turns it off; the tests set STORYBOARD_NO_WATCH=1 so a throw-away project never
    touches the real Downloads folder (an explicit true still wins)."""
    wd = config().get("watch_downloads")
    return wd is True or (wd is not False and not os.environ.get("STORYBOARD_NO_WATCH"))


def downloads_dir():
    import watch
    return watch.downloads_dir()


def version():
    for p in (os.path.join(ENGINE, "VERSION"), os.path.join(ROOT, "VERSION")):
        try:
            return open(p, encoding="utf-8").read().strip()
        except OSError:
            pass
    return ""


def key_source():
    if voices.env_file_key():
        return ".env"
    return "env" if os.environ.get("OPENROUTER_API_KEY", "").strip() else ""


def get():
    src = key_source()
    d = config().get("downloads")
    return dict(key_set=bool(src), key_source=src, watch=watch_enabled(), downloads=downloads_dir(),
                downloads_custom=d.strip() if isinstance(d, str) else "", version=version(),
                image_provider=config().get("image_provider") or "flow", style_default=config().get("style_default") or "", edit_style=config().get("edit_style") or "")


def _set_key(key, env="OPENROUTER_API_KEY", path=None):
    key = (key or "").strip().strip("\"'")
    if not re.fullmatch(r"[\x21-\x7e]{8,400}", key):
        raise ValueError("کلید درست به نظر نمی‌رسه (فقط حروف و عدد انگلیسی، بدون فاصله)")
    _env_lines(env, key, path or ENV)


def _env_lines(env, key, path):
    """Rewrite .env: drop the old `env=` line, add the new one (key None = only drop)."""
    lines = open(path, encoding="utf-8").read().splitlines() if os.path.exists(path) else []
    kl = re.compile(r"\s*%s\s*=" % re.escape(env))
    lines = [l for l in lines if not kl.match(l)] + ([env + "=" + key] if key else [])
    write_lines(path, lines)


def _set_config(patch):
    cfg = config()
    for k, v in patch.items():
        if v is None:
            cfg.pop(k, None)
        else:
            cfg[k] = v
    tmp = CFG + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
    os.replace(tmp, CFG)


def save(d):
    """{key?, downloads?, watch_downloads?}: only the fields that are present change. Returns the new state (and a note if an
    environment variable hides the .env key)."""
    note = ""
    if "key" in d:
        svc = d.get("service")
        if svc:
            import imagegen
            env = imagegen.key_envs().get(svc)
            if not env:
                raise ValueError("سرویس ناشناخته است")
            _set_key(str(d["key"]), env)
        else:
            _set_key(str(d["key"]))
    if "image_provider" in d:
        import imagegen
        if not isinstance(d["image_provider"], str) or d["image_provider"] not in imagegen.PROVIDERS:
            raise ValueError("سرویس ناشناخته است")
        patch_ip = d["image_provider"]
    patch = {"image_provider": patch_ip} if "image_provider" in d else {}
    if "style_default" in d:
        import styles
        n = str(d["style_default"] or "").strip()
        if n and not styles.resolve(n)[0]:
            raise ValueError("این سبک پیدا نشد: " + n)
        patch["style_default"] = n or None
    if "edit_style" in d:
        n = str(d["edit_style"] or "").strip()
        if n:
            from fx import catalog
            st = catalog.styles().get(n)
            if not st or st.get("status") != "active":
                raise ValueError("این سبک ادیت فعال نیست: " + n)
        patch["edit_style"] = n or None
    if "downloads" in d:
        p = str(d["downloads"] or "").strip()
        if p:
            if not os.path.isdir(os.path.expanduser(p) if os.path.isabs(os.path.expanduser(p)) else os.path.join(ROOT, p)):
                raise ValueError("این پوشه وجود نداره: " + p)
            patch["downloads"] = p
        else:
            patch["downloads"] = None
    if "watch_downloads" in d:
        if not isinstance(d["watch_downloads"], bool):
            raise ValueError("watch_downloads باید روشن یا خاموش باشه")
        patch["watch_downloads"] = d["watch_downloads"]
    if "style_default" in d:
        import promptstyle, kitcore
        root = os.path.dirname(os.path.abspath(CFG))
        default = patch.get("style_default") or ""
        path, lines, before = promptstyle.prepare(root, default)
        if lines is not None:
            promptstyle.record_before(root, before, default)
            kitcore.write_lines(path, lines)
        try:
            if patch:
                _set_config(patch)
        except Exception:
            if lines is not None:
                import history
                history.write_bytes(path, before)
            raise
    elif patch:
        _set_config(patch)
    return dict(ok=True, note=note, **get())


def test_key():
    """Ask OpenRouter about the key (GET /key). Never returns the key itself."""
    key = voices.load_key()
    if not key:
        return dict(ok=False, message="هنوز کلیدی تنظیم نشده.")
    try:
        r = voices._get("/key", key).get("data", {})
    except Exception as e:
        code = getattr(e, "code", None)
        where = "فایل .env پروژه" if key_source() == ".env" else "متغیر محیطی OPENROUTER_API_KEY ویندوز"
        return dict(ok=False, message="کلید رد شد (HTTP %s) · منبع: %s." % (code, where) if code else "اتصال برقرار نشد: %s" % str(e)[:80])
    left = r.get("limit_remaining")
    return dict(ok=True, message="کلید درسته" + (" · اعتبار باقی‌مانده: %s دلار" % round(left, 2) if isinstance(left, (int, float)) else ""))
