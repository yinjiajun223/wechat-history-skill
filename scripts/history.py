"""Read a single authorized chat. No raw output mode."""
import argparse
import collections
import csv
import datetime as dt
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

UNKNOWN = "unverified"
MAX_ROWS = 200000
WARNING_TEXT = {
    "unverified_sender_labels": "发送者使用未核实标签，标签只在本次结果页有效。",
    "unknown_senders": "部分消息没有发送者信息，相关身份未核实。",
    "self_id_unmatched": "--self-id 没有匹配到本次数据中的稳定 sender_id。",
    "keyword_scoped_to_page": "关键词只筛选了当前 CLI 页面，后续页面可能仍有匹配消息。",
    "partial_data": "数据源报告了部分失败，结果可能不完整。",
    "more_pages": "仍可能有更多消息，请使用 next_offset 继续查询。",
}


class RequestError(ValueError):
    """Only fixed messages without private values may be shown to the caller."""


def require(ok, reason):
    if not ok:
        raise RequestError(reason)


def cli_command():
    path = shutil.which("wechat-cli")
    if not path or Path(path).suffix.lower() in (".bat", ".cmd", ".ps1"):
        return None
    if Path(path).resolve().parent == Path.cwd().resolve():
        return None
    return path


def external(chat, start, end, limit, offset, exe, resolve_media=False):
    require(exe, "No trusted wechat-cli executable in PATH. Install separately or use --file.")
    cmd = [exe, "history", "--format", "json", "--start-time", start,
           "--end-time", end, "--limit", str(limit), "--offset", str(offset), "--", chat]
    if resolve_media:
        cmd.insert(-2, "--media")
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    try:
        proc = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                              timeout=120, env=env)
    except subprocess.TimeoutExpired:
        raise RequestError("CLI query timed out after 120 seconds. Narrow the date range or lower --limit.")
    except OSError:
        raise RequestError("Could not start wechat-cli. Check that the executable is installed and trusted.")
    require(proc.returncode == 0, "CLI query failed. Check configuration and chat locally.")
    try:
        return json.loads(proc.stdout.decode("utf-8-sig"))
    except (UnicodeError, json.JSONDecodeError):
        raise RequestError("CLI returned invalid JSON. Check the wechat-cli version and --format json support.")


def unpack(payload, chat):
    if isinstance(payload, list):
        return payload, None, False
    require(isinstance(payload, dict), "Expected JSON object or array.")
    require(chat in (payload.get("chat"), payload.get("username")), "Chat mismatch; use exact name or ID.")
    rows = payload.get("messages_structured", payload.get("messages"))
    require(isinstance(rows, list) and payload.get("count", len(rows)) == len(rows),
            "Invalid message array or inconsistent count.")
    return rows, payload.get("is_group"), bool(payload.get("failures"))


def parse(row):
    if isinstance(row, str):
        match = re.fullmatch(r"\[(\d{4}-\d\d-\d\d \d\d:\d\d(?::\d\d)?)\] (.*)", row, re.S)
        require(match, "Unsupported CLI line format.")
        stamp, text = match.groups()
        label, sep, tail = text.partition(": ")
        # CLI labels are hints only. Never assume an unlabeled line is self.
        if sep and 0 < len(label) <= 64 and "\n" not in label:
            return dt.datetime.fromisoformat(stamp), label, tail, False, ""
        return dt.datetime.fromisoformat(stamp), "", text, False, ""
    require(isinstance(row, dict), "Expected object rows.")
    stamp = row.get("time")
    content = row.get("content")
    sender_id = row.get("sender_id") or ""
    label = row.get("sender") or ""
    media_path = row.get("media_path") or ""
    require(all(isinstance(v, str) for v in [stamp, content, sender_id, label, media_path])
            and re.fullmatch(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?", stamp),
            "Expected local time and content, optional string sender_id/sender.")
    return dt.datetime.fromisoformat(stamp), sender_id or label, content, bool(sender_id), media_path


def redact(text, names):
    candidates = sorted({name for name in names
                         if name and name not in {"[private]", "[number]", "[name]"}},
                        key=len, reverse=True)
    parts = [
        r"(?P<private>https?://\S+|[\w.+-]+@[\w.-]+\.\w+|wxid_[a-zA-Z0-9_-]+)",
        r"(?P<number>(?<!\d)(?:\+?\d[ \-]?){7,19}[Xx]?)",
    ]
    if candidates:
        parts.append(r"(?P<name>" + "|".join(re.escape(name) for name in candidates) + ")")
    pattern = re.compile("|".join(parts), flags=re.I)

    def replace(match):
        if match.lastgroup == "private":
            return "[private]"
        if match.lastgroup == "number":
            return "[number]"
        return "[name]"

    return pattern.sub(replace, text)


def read(args):
    if args.file:
        require(args.file.suffix.lower() in (".json", ".csv"), "Use UTF-8 JSON or CSV.")
        with args.file.open(encoding="utf-8-sig", newline="") as src:
            if args.file.suffix.lower() == ".csv":
                reader = csv.DictReader(src)
                require({"time", "content"} <= set(reader.fieldnames or []), "Invalid CSV header.")
                payload = list(reader)
            else:
                payload = json.load(src)
    else:
        payload = external(args.chat, args.since, args.until, args.limit, args.offset,
                           cli_command(), getattr(args, "media", False))
        require(isinstance(payload, dict), "CLI did not identify the chat.")
    rows, group, partial = unpack(payload, args.chat)
    if not args.file:
        require(len(rows) <= args.limit and payload.get("offset") == args.offset,
                "CLI page does not match request.")
    data = []
    names = {args.chat, *args.mask}
    if isinstance(payload, dict):
        for field in ("chat", "username"):
            if isinstance(payload.get(field), str):
                names.add(payload[field])
    for row in rows:
        if isinstance(row, dict):
            require(row.get("chat", args.chat) == args.chat, "Mixed chat input.")
        stamp, sender, content, stable, media_path = parse(row)
        if isinstance(row, dict) and row.get("sender"):
            names.add(row["sender"])
        if sender and not stable:
            names.add(sender)
        if not args.since <= stamp.date().isoformat() <= args.until:
            require(args.file, "CLI returned an out-of-range message.")
            continue
        if args.keyword and args.keyword.casefold() not in content.casefold():
            continue
        display_sender = ""
        if isinstance(row, dict):
            display_sender = row.get("sender") or ""
        elif not stable:
            display_sender = sender
        if media_path:
            content = content.replace(media_path, "[本地媒体]")
        data.append((stamp, sender, content, stable, display_sender, media_path))
    data.sort(key=lambda v: v[0])
    if args.file:
        last = len(data) - args.offset
        more = last > args.limit
        data = data[max(0, last-args.limit):max(0, last)]
    else:
        more = len(rows) == args.limit
    return data, names, group, partial, more, len(rows)


def summarize(args):
    data, names, group, partial, more, scanned = read(args)
    aliases, people, months, hours = {}, collections.Counter(), collections.Counter(), [0]*24
    stable_senders, label_senders = set(), set()
    display_senders = getattr(args, "show_senders", False)
    display_media = getattr(args, "media", False)
    display_keys, sender_legend = {}, {}
    media_items = []
    turns, previous, unknown_messages = 0, None, 0
    self_id_matched = False
    excerpts = collections.deque(maxlen=args.excerpts) if args.excerpts else None
    for stamp, sender, content, stable, display_sender, media_path in data:
        if not sender:
            who = UNKNOWN
            unknown_messages += 1
        elif stable and sender == args.self_id:
            who = "self"
            stable_senders.add(sender)
            self_id_matched = True
        else:
            key = (stable, sender)
            prefix = "id" if stable else "label"
            who = aliases.setdefault(key, prefix + str(len(aliases)+1))
            (stable_senders if stable else label_senders).add(sender)
        output_who = who
        if display_senders and display_sender:
            output_who = display_sender
            previous_owner = display_keys.get(output_who)
            if previous_owner and previous_owner != who:
                output_who = f"{display_sender} [{who}]"
            display_keys.setdefault(output_who, who)
            sender_legend.setdefault(who, dict(sender_id=sender if stable else "",
                                                sender=display_sender, verified=stable))
        people[output_who] += 1
        if display_media and media_path:
            media_items.append(dict(time=stamp.isoformat(" ", "minutes"),
                                    sender=output_who, path=media_path))
        if previous and previous != who and UNKNOWN not in (previous, who):
            turns += 1
        previous = who
        months[stamp.strftime("%Y-%m")] += 1
        hours[stamp.hour] += 1
        if excerpts is not None:
            excerpts.append(dict(time=stamp.isoformat(" ", "minutes"), sender=output_who,
                                 content=redact(content, names)[:500]))

    if stable_senders and not label_senders and not unknown_messages:
        identity_mode = "stable_ids"
    elif label_senders and not stable_senders and not unknown_messages:
        identity_mode = "display_labels"
    elif not stable_senders and not label_senders:
        identity_mode = "unknown"
    else:
        identity_mode = "mixed"

    warnings = []
    if label_senders:
        warnings.append("unverified_sender_labels")
    if unknown_messages:
        warnings.append("unknown_senders")
    if args.self_id and not self_id_matched:
        warnings.append("self_id_unmatched")
    if args.keyword and not args.file:
        warnings.append("keyword_scoped_to_page")
    if partial:
        warnings.append("partial_data")
    if more:
        warnings.append("more_pages")

    result = dict(
        count=len(data), rows_read=scanned, partial=partial, more_possible=more,
        next_offset=args.offset + args.limit if more else None,
        group=group if isinstance(group, bool) else None,
        active_days=len({r[0].date() for r in data}), senders=people,
        adjacent_sender_changes=turns, months=months, hours=hours,
        query=dict(chat=args.chat, since=args.since, until=args.until,
                   keyword=args.keyword, limit=args.limit, offset=args.offset,
                   show_senders=display_senders, media=display_media,
                   source="file" if args.file else "wechat-cli"),
        identity_mode=identity_mode,
        stable_sender_count=len(stable_senders),
        label_sender_count=len(label_senders),
        unknown_sender_count=unknown_messages,
        self_id_provided=bool(args.self_id),
        self_id_matched=self_id_matched if args.self_id else None,
        warnings=warnings,
        generated_at=dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    )
    if display_senders:
        result["sender_legend"] = sender_legend
    if display_media:
        result["media_items"] = media_items
    if excerpts is not None:
        result["redacted_excerpts"] = list(excerpts)
    return result


def report(result, path):
    require(path.suffix.lower() == ".html", "Report must end in .html.")
    query = result.get("query", {})
    identity_text = {
        "stable_ids": "稳定 sender_id",
        "display_labels": "未核实昵称标签",
        "mixed": "稳定 ID 与未核实标签混合",
        "unknown": "发送者未知",
    }.get(result.get("identity_mode"), "未说明")
    source_text = "本地文件" if query.get("source") == "file" else "wechat-cli"
    period = f"{query.get('since', '未指定')} 至 {query.get('until', '未指定')}"
    keyword = query.get("keyword") or "无"
    page = f"offset {query.get('offset', 0)}，limit {query.get('limit', 0)}"
    chunks = [
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width">',
        '<title>微信记录统计</title><style>body{max-width:820px;margin:4% auto;padding:20px;'
        'font:16px/1.6 system-ui;color:#143e43;background:#faf9f5}h1{font-size:30px} '
        'table{width:100%;border-collapse:collapse;margin:10px 0 28px}th,td{padding:7px 8px;'
        'border-bottom:1px solid #d8e2df;text-align:left;vertical-align:middle}th{font-weight:600}'
        'progress{accent-color:#06776b;width:min(48vw,340px);max-width:100%}aside{padding:12px 16px;'
        'background:#fff4d6;border-left:4px solid #c08300;margin:16px 0}dl{display:grid;'
        'grid-template-columns:max-content 1fr;gap:4px 18px}dt{font-weight:600}@media(max-width:560px){'
        'body{margin:0 auto;padding:14px;font-size:15px}dl{grid-template-columns:1fr}dt{margin-top:6px}}'
        '</style></head><body>',
        '<h1>微信记录统计</h1>',
        f"<p>{result['count']} 条记录 · {result['active_days']} 个活跃日</p>",
        '<dl>',
        f"<dt>会话</dt><dd>{html.escape(str(query.get('chat', '未指定')))}</dd>",
        f"<dt>时间范围</dt><dd>{html.escape(period)}</dd>",
        f"<dt>数据源</dt><dd>{html.escape(source_text)}</dd>",
        f"<dt>关键词</dt><dd>{html.escape(str(keyword))}</dd>",
        f"<dt>分页</dt><dd>{html.escape(page)}</dd>",
        f"<dt>已读取</dt><dd>{result.get('rows_read', 0)} 行，筛选后 {result['count']} 条</dd>",
        f"<dt>身份状态</dt><dd>{html.escape(identity_text)}</dd>",
        f"<dt>生成时间</dt><dd>{html.escape(str(result.get('generated_at', '未记录')))}</dd>",
        '</dl>',
        '<p>发送者标签不代表已核实身份，消息数量不衡量感情投入。</p>',
    ]
    warnings = result.get("warnings", [])
    if warnings:
        chunks.append('<aside><strong>查询提示</strong><ul>')
        for warning in warnings:
            chunks.append(f"<li>{html.escape(WARNING_TEXT.get(warning, warning))}</li>")
        chunks.append('</ul></aside>')
    def add_table(title, values, formatter=str):
        chunks.append(f"<h2>{html.escape(title)}</h2><table><thead><tr>"
                      '<th scope="col">项目</th><th scope="col">条数</th><th scope="col">分布</th>'
                      '</tr></thead><tbody>')
        top = max(values.values(), default=0) or 1
        for label, value in values.items():
            label_text = formatter(label)
            chunks.append(f'<tr><th scope="row">{html.escape(str(label_text))}</th>'
                          f'<td>{value}</td><td><progress aria-label="{html.escape(str(label_text))} '
                          f' {value} 条" value="{value}" max="{top}"></progress></td></tr>')
        chunks.append('</tbody></table>')

    add_table("发送者", result["senders"])
    add_table("月份", result["months"])
    add_table("小时", dict(enumerate(result["hours"])), lambda value: f"{value:02d}:00")
    chunks.append('</body></html>')
    with path.open("x", encoding="utf-8") as out:
        out.write("\n".join(chunks))


def doctor_status():
    path = cli_command()
    python_supported = sys.version_info >= (3, 10)
    cli_help_supported = None
    if path:
        try:
            proc = subprocess.run([path, "history", "--help"], capture_output=True,
                                  stdin=subprocess.DEVNULL, timeout=10)
            output_parts = []
            for part in (proc.stdout, proc.stderr):
                if isinstance(part, bytes):
                    output_parts.append(part.decode("utf-8", errors="replace"))
                elif part:
                    output_parts.append(str(part))
            help_text = "".join(output_parts)
            required = ("--format", "--start-time", "--end-time", "--limit", "--offset")
            cli_help_supported = proc.returncode == 0 and all(item in help_text for item in required)
        except (OSError, subprocess.SubprocessError):
            cli_help_supported = False
    warnings = []
    if not python_supported:
        warnings.append("python_version_unsupported")
    if not path:
        warnings.append("wechat_cli_not_found")
    elif cli_help_supported is False:
        warnings.append("wechat_cli_contract_unknown")
    return dict(
        python=sys.version.split()[0], python_supported=python_supported,
        cli_detected=bool(path), cli_path=path, cli_help_supported=cli_help_supported,
        files_supported=True, warnings=warnings,
        status="ok" if python_supported and cli_help_supported is not False else "check",
    )


def main():
    epilog = ("Examples:\n"
              "  python scripts/history.py --doctor\n"
              "  python scripts/history.py --file examples/demo.json --chat 演示群 "
              "--since 2026-01-01 --until 2026-01-02 --report demo.html\n"
              "  --excerpts requires --consent and an explicit privacy decision.\n"
              "  --show-senders displays sender names returned by the data source.")
    ap = argparse.ArgumentParser(description=__doc__, epilog=epilog,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--doctor", action="store_true", help="检查 Python、文件模式和 wechat-cli 可用性")
    ap.add_argument("--file", type=Path, help="读取 UTF-8 JSON 或 CSV 文件，不调用 wechat-cli")
    ap.add_argument("--chat", help="精确的会话名称或唯一标识")
    ap.add_argument("--since", help="包含当天，格式为 YYYY-MM-DD")
    ap.add_argument("--until", help="包含当天，格式为 YYYY-MM-DD")
    ap.add_argument("--keyword", help="在返回页面内筛选消息正文")
    ap.add_argument("--offset", type=int, default=0, help="从最新结果跳过的消息数，默认 0")
    ap.add_argument("--limit", type=int, default=500, help="每页最多读取的消息数，默认 500")
    ap.add_argument("--self-id", help="仅填写已确认的 sender_id，用于标记本人")
    ap.add_argument("--show-senders", action="store_true",
                    help="显示数据源返回的发送者名称，名称仍可能重名或未核实")
    ap.add_argument("--media", action="store_true",
                    help="请求外部 CLI 返回本地媒体路径，需单独确认并加 --consent")
    ap.add_argument("--mask", action="append", default=[], help="额外脱敏词，可重复指定")
    ap.add_argument("--report", type=Path, help="写入新的 HTML 报告文件，不覆盖已有文件")
    ap.add_argument("--excerpts", type=int, default=0, help="获准后最多输出的脱敏正文条数")
    ap.add_argument("--consent", action="store_true", help="确认允许输出本次请求范围内的脱敏正文")
    args = ap.parse_args()
    if args.doctor:
        print(json.dumps(doctor_status(), ensure_ascii=False))
        return
    require(args.chat and args.chat.strip() and args.since and args.until,
            "Specify --chat, --since and --until.")
    for day in [args.since, args.until]:
        try:
            valid_day = dt.date.fromisoformat(day).isoformat() == day
        except ValueError:
            valid_day = False
        require(valid_day, "Use YYYY-MM-DD.")
    require(args.since <= args.until and 0 < args.limit <= MAX_ROWS and args.offset >= 0,
            "Invalid range, limit or offset.")
    require(0 <= args.excerpts <= MAX_ROWS, "Excerpt count must be between 0 and 200000.")
    require(not args.excerpts or args.consent,
            "Use --consent with --excerpts after confirming the content-sharing scope.")
    require(not args.media or args.consent,
            "Use --consent with --media after confirming the media-sharing scope.")
    result = summarize(args)
    if args.report:
        report(result, args.report)
        result["report_path"] = str(args.report)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except RequestError as exc:
        sys.exit(str(exc))
    except FileExistsError:
        sys.exit("Report already exists. Choose a new --report path; existing files are never overwritten.")
    except FileNotFoundError:
        sys.exit("Input file or report directory was not found. Check --file and --report paths.")
    except PermissionError:
        sys.exit("Permission denied while reading input or writing the report. Check local permissions.")
    except json.JSONDecodeError:
        sys.exit("Invalid JSON input. Check UTF-8 encoding and JSON syntax.")
    except csv.Error:
        sys.exit("Invalid CSV input. Check the UTF-8 header and quoted fields.")
    except (OSError, subprocess.SubprocessError, UnicodeError):
        sys.exit("Local read, report write or CLI failed. Check input, permissions and timeout.")
    except (ValueError, TypeError, OverflowError):
        sys.exit("Invalid request, missing consent or unsupported response. Check --help and README.")
