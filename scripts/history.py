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


def external(chat, start, end, limit, offset, exe):
    require(exe, "No trusted wechat-cli executable in PATH. Install separately or use --file.")
    cmd = [exe, "history", "--format", "json", "--start-time", start,
           "--end-time", end, "--limit", str(limit), "--offset", str(offset), "--", chat]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    proc = subprocess.run(cmd, capture_output=True, stdin=subprocess.DEVNULL,
                          timeout=120, env=env)
    require(proc.returncode == 0, "CLI query failed. Check configuration and chat locally.")
    return json.loads(proc.stdout.decode("utf-8-sig"))


def unpack(payload, chat):
    if isinstance(payload, list):
        return payload, None, False
    require(isinstance(payload, dict), "Expected JSON object or array.")
    require(chat in (payload.get("chat"), payload.get("username")), "Chat mismatch; use exact name or ID.")
    rows = payload.get("messages")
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
            return dt.datetime.fromisoformat(stamp), label, tail, False
        return dt.datetime.fromisoformat(stamp), "", text, False
    require(isinstance(row, dict), "Expected object rows.")
    stamp = row.get("time")
    content = row.get("content")
    sender_id = row.get("sender_id") or ""
    label = row.get("sender") or ""
    require(all(isinstance(v, str) for v in [stamp, content, sender_id, label])
            and re.fullmatch(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?", stamp),
            "Expected local time and content, optional string sender_id/sender.")
    return dt.datetime.fromisoformat(stamp), sender_id or label, content, bool(sender_id)


def redact(text, names):
    text = re.sub(r"https?://\S+|[\w.+-]+@[\w.-]+\.\w+|wxid_[a-zA-Z0-9_-]+",
                  "[private]", text, flags=re.I)
    text = re.sub(r"(?<!\d)(?:\+?\d[ \-]?){7,19}[Xx]?", "[number]", text)
    for name in sorted(set(names), key=len, reverse=True):
        if name:
            text = text.replace(name, "[name]")
    return text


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
        payload = external(args.chat, args.since, args.until, args.limit, args.offset, cli_command())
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
        stamp, sender, content, stable = parse(row)
        if isinstance(row, dict) and row.get("sender"):
            names.add(row["sender"])
        names.add(sender)
        if not args.since <= stamp.date().isoformat() <= args.until:
            require(args.file, "CLI returned an out-of-range message.")
            continue
        if args.keyword and args.keyword.casefold() not in content.casefold():
            continue
        data.append((stamp, sender, content, stable))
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
    turns, previous = 0, None
    excerpts = collections.deque(maxlen=args.excerpts) if args.excerpts else None
    for stamp, sender, content, stable in data:
        if not sender:
            who = UNKNOWN
        elif stable and sender == args.self_id:
            who = "self"
        else:
            key = (stable, sender)
            prefix = "id" if stable else "label"
            who = aliases.setdefault(key, prefix + str(len(aliases)+1))
        people[who] += 1
        if previous and previous != who and UNKNOWN not in (previous, who):
            turns += 1
        previous = who
        months[stamp.strftime("%Y-%m")] += 1
        hours[stamp.hour] += 1
        if excerpts is not None:
            excerpts.append(dict(time=stamp.isoformat(" ", "minutes"), sender=who,
                                 content=redact(content, names)[:500]))
    result = dict(count=len(data), rows_read=scanned, partial=partial, more_possible=more,
                  group=group if isinstance(group, bool) else None,
                  active_days=len({r[0].date() for r in data}), senders=people,
                  adjacent_sender_changes=turns, months=months, hours=hours)
    if excerpts is not None:
        result["redacted_excerpts"] = list(excerpts)
    return result


def report(result, path):
    require(path.suffix.lower() == ".html", "Report must end in .html.")
    chunks = ['<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">',
              '<title>微信互动概览</title><style>body{max-width:760px;margin:4% auto;padding:20px;'
              'font:17px/1.6 system-ui;color:#143e43;background:#faf9f5}progress{accent-color:#06776b;'
              'width:48%}label{display:inline-block;width:32%}h1{font-size:30px}</style>',
              '<h1>微信互动概览</h1>', f"{result['count']} 条记录 · {result['active_days']} 个活跃日",
              '<p>仅统计本页。标签不代表已核实身份，消息数量不衡量感情投入。</p>']
    if result["partial"] or result["more_possible"]:
        chunks.append("<strong>数据可能不完整，请核对查询范围和分页。</strong>")
    for name, values in [("发送者", result["senders"]), ("月份", result["months"]),
                         ("小时", dict(enumerate(result["hours"])))]:
        chunks.append(f"<h2>{name}</h2>")
        top = max(values.values(), default=0) or 1
        for label, value in values.items():
            chunks.append(f'<div><label>{html.escape(str(label))}</label>'
                          f'<progress value="{value}" max="{top}"></progress> {value}</div>')
    with path.open("x", encoding="utf-8") as out:
        out.write("\n".join(chunks))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--doctor", action="store_true")
    ap.add_argument("--file", type=Path)
    ap.add_argument("--chat")
    ap.add_argument("--since")
    ap.add_argument("--until")
    ap.add_argument("--keyword")
    ap.add_argument("--offset", type=int, default=0)
    ap.add_argument("--limit", type=int, default=500)
    ap.add_argument("--self-id")
    ap.add_argument("--mask", action="append", default=[])
    ap.add_argument("--report", type=Path)
    ap.add_argument("--excerpts", type=int, default=0)
    ap.add_argument("--consent", action="store_true")
    args = ap.parse_args()
    if args.doctor:
        print(json.dumps(dict(python=sys.version.split()[0], cli_detected=bool(cli_command()),
                              files_supported=True)))
        return
    require(args.chat and args.chat.strip() and args.since and args.until,
            "Specify --chat, --since and --until.")
    for day in [args.since, args.until]:
        require(dt.date.fromisoformat(day).isoformat() == day, "Use YYYY-MM-DD.")
    require(args.since <= args.until and 0 < args.limit <= MAX_ROWS and args.offset >= 0,
            "Invalid range, limit or offset.")
    require(0 <= args.excerpts <= MAX_ROWS and (not args.excerpts or args.consent),
            "Content requires explicit consent and 1-200000 excerpts.")
    result = summarize(args)
    if args.report:
        report(result, args.report)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        main()
    except RequestError as exc:
        sys.exit(str(exc))
    except (OSError, subprocess.SubprocessError, UnicodeError, csv.Error, json.JSONDecodeError):
        sys.exit("Local read, report write or CLI failed. Check input, permissions and timeout.")
    except (ValueError, TypeError, OverflowError):
        sys.exit("Invalid request, missing consent or unsupported response. Check --help and README.")
