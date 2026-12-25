#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
from hashlib import sha256
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).parent))
from config import CLASH_RULES, CORE_FROM_LOON, UA_CLASH, UA_LOON  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
CORE_DIR = ROOT / 'upstream' / 'core'
LOON_DIR = ROOT / 'upstream' / 'loon'
REPORT_PATH = ROOT / 'upstream' / '_sync_report.json'
FAILED_REPORT_PATH = ROOT / 'upstream' / '_sync_report.failed.json'

LOON_REMOTE_SOURCES = {  # NEW_BATCH_2026_10
    'LAN_SPLITTER': 'https://kelee.one/Tool/Loon/Lsr/LAN_SPLITTER.lsr',
    'REGION_SPLITTER': 'https://kelee.one/Tool/Loon/Lsr/REGION_SPLITTER.lsr',
    'AI': 'https://kelee.one/Tool/Loon/Lsr/AI.lsr',
    'OpenAI': 'https://rule.kelee.one/Loon/OpenAI.lsr',
    'Claude': 'https://rule.kelee.one/Loon/Claude.lsr',
    'Gemini': 'https://rule.kelee.one/Loon/Gemini.lsr',
    'Anthropic': 'https://rule.kelee.one/Loon/Anthropic.lsr',
    'Copilot': 'https://rule.kelee.one/Loon/Copilot.lsr',
    'Netflix': 'https://rule.kelee.one/Loon/Netflix.lsr',
    'Disney': 'https://rule.kelee.one/Loon/Disney.lsr',
    'YouTube': 'https://rule.kelee.one/Loon/YouTube.lsr',
    'Spotify': 'https://rule.kelee.one/Loon/Spotify.lsr',
    'HBO': 'https://rule.kelee.one/Loon/HBO.lsr',
    'PrimeVideo': 'https://rule.kelee.one/Loon/PrimeVideo.lsr',
    'DiscoveryPlus': 'https://rule.kelee.one/Loon/DiscoveryPlus.lsr',
    'Bahamut': 'https://rule.kelee.one/Loon/Bahamut.lsr',
    'Telegram': 'https://rule.kelee.one/Loon/Telegram.lsr',
    'Twitter': 'https://rule.kelee.one/Loon/Twitter.lsr',
    'Facebook': 'https://rule.kelee.one/Loon/Facebook.lsr',
    'Instagram': 'https://rule.kelee.one/Loon/Instagram.lsr',
    'Apple': 'https://rule.kelee.one/Loon/Apple.lsr',
    'AppleAccount': 'https://kelee.one/Tool/Loon/Lsr/AppleAccount.lsr',
    'AppStore': 'https://kelee.one/Tool/Loon/Lsr/AppStore.lsr',
    'AppleTV': 'https://rule.kelee.one/Loon/AppleTV.lsr',
    'Google': 'https://rule.kelee.one/Loon/Google.lsr',
    'GoogleFCM': 'https://rule.kelee.one/Loon/GoogleFCM.lsr',
    'OneDrive': 'https://rule.kelee.one/Loon/OneDrive.lsr',
    'Microsoft': 'https://rule.kelee.one/Loon/Microsoft.lsr',
    'GitHub': 'https://rule.kelee.one/Loon/GitHub.lsr',
    'TikTok': 'https://kelee.one/Tool/Loon/Lsr/TikTok.lsr',
    'Game': 'https://rule.kelee.one/Loon/Game.lsr',
    'Speedtest': 'https://rule.kelee.one/Loon/Speedtest.lsr',
    'ChinaDownloadCDN': 'https://kelee.one/Tool/Loon/Lsr/ChinaDownloadCDN.lsr',
    'InternationalDownloadCDN': 'https://kelee.one/Tool/Loon/Lsr/InternationalDownloadCDN.lsr',
    'Steam': 'https://rule.kelee.one/Loon/Steam.lsr',
    'ReelShort': 'https://kelee.one/Tool/Loon/Lsr/ReelShort.lsr',
    'Proxy': 'https://kelee.one/Tool/Loon/Lsr/Proxy.lsr',
    'Direct': 'https://kelee.one/Tool/Loon/Lsr/Direct.lsr',
    # --- 2026-10-08 用户指定扩充（与 config.CLASH_RULES 两侧同加）---
    'PayPal': 'https://rule.kelee.one/Loon/PayPal.lsr',
    'Amazon': 'https://rule.kelee.one/Loon/Amazon.lsr',
    'WeChat': 'https://rule.kelee.one/Loon/WeChat.lsr',
    'Weibo': 'https://rule.kelee.one/Loon/Weibo.lsr',
    'Bing': 'https://rule.kelee.one/Loon/Bing.lsr',
    'Twitch': 'https://rule.kelee.one/Loon/Twitch.lsr',
    # --- 2026-10-27 启用分类扩充（与 config.CLASH_RULES / config.CORE_FROM_LOON 成对）---
    'Emos': 'https://raw.githubusercontent.com/binaryu/emos-proxy-rule/main/rules/emos-loon.list',
    'DouYin': 'https://rule.kelee.one/Loon/DouYin.lsr',
    'Soul': 'https://raw.githubusercontent.com/fmz200/wool_scripts/main/Loon/rule/Soul.list',
    'TestFlight': 'https://rule.kelee.one/Loon/TestFlight.lsr',
    'AppleAll': 'https://raw.githubusercontent.com/fmz200/wool_scripts/main/Loon/rule/AppleAll.list',
    'GoogleVoice': 'https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/Loon/GoogleVoice/GoogleVoice.list',
    'Line': 'https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/Loon/Line/Line.list',
    'LinkedIn': 'https://raw.githubusercontent.com/blackmatrix7/ios_rule_script/master/rule/Loon/LinkedIn/LinkedIn.list',
    'OKX': 'https://raw.githubusercontent.com/fmz200/wool_scripts/main/Loon/rule/OKX.list',
    'Binance': 'https://raw.githubusercontent.com/fmz200/wool_scripts/main/Loon/rule/Binance.list',
    'Global': 'https://rule.kelee.one/Loon/Global.lsr',
}

# Clash / OpenClash rule providers do not support Loon-only matchers. Keep only types that
# mihomo (OpenClash) can evaluate in a rule provider; everything else is dropped at the Core side.
# Loon output is copied verbatim and keeps its original semantics.
CORE_ALLOWED_TYPES = {
    'DOMAIN', 'DOMAIN-SUFFIX', 'DOMAIN-KEYWORD', 'DOMAIN-WILDCARD', 'DOMAIN-REGEX',
    'IP-CIDR', 'IP-CIDR6', 'IP-SUFFIX', 'SRC-IP-CIDR', 'SRC-IP-CIDR6', 'SRC-IP-SUFFIX',
    'GEOIP', 'GEOSITE', 'SRC-GEOIP', 'SRC-IP-ASN', 'IP-ASN',
    'SRC-PORT', 'DST-PORT', 'IN-PORT', 'IN-TYPE', 'IN-USER', 'IN-NAME',
    'NETWORK', 'DSCP', 'UID',
    'AND', 'OR', 'NOT',
    'PROCESS-NAME', 'PROCESS-PATH', 'PROCESS-NAME-WILDCARD', 'PROCESS-PATH-WILDCARD',
    'PROCESS-NAME-REGEX', 'PROCESS-PATH-REGEX',
}
CORE_LOGIC_TYPES = {'AND', 'OR', 'NOT'}
CORE_NO_RESOLVE_TYPES = {'IP-CIDR', 'IP-CIDR6', 'IP-SUFFIX', 'GEOIP', 'IP-ASN', 'SRC-IP-CIDR', 'SRC-IP-CIDR6'}
# Matchers whose payload may legally contain commas and must be taken verbatim.
REGEX_VALUE_TYPES = {'DOMAIN-REGEX', 'PROCESS-NAME-REGEX', 'PROCESS-PATH-REGEX'}

UA_POOL_CLASH = ['clash.meta', 'clash.meta/1.18.10', 'mihomo/1.18.10', 'ClashforWindows/0.20.39']
UA_POOL_LOON = [UA_LOON, 'Loon/840 CFNetwork/1494.0.7 Darwin/23.4.0', 'Loon/838 CFNetwork/1490.0.4 Darwin/23.2.0']
# Egern is only used as a last-resort UA for rule.kelee.one, whose CDN rejects Loon/Clash user agents.
UA_EGERN = 'Egern/1.0.0'
KEELE_HOSTS = ('rule.kelee.one', 'kelee.one')
BROWSER_UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
BAD_MARKERS = ('<!doctype html', '<html', 'just a moment', 'cf-chl', 'forbidden', 'access denied')


# Only known transient failures qualify for a single, delayed retry. Never
# classify failures by searching an untrusted response body or error string.
TRANSIENT_CODES = {
    'timeout', 'curl5', 'curl6', 'curl7', 'curl16', 'curl18', 'curl28', 'curl35',
    'curl52', 'curl55', 'curl56', 'curl92',
    'HTTP408', 'HTTP500', 'HTTP502', 'HTTP503', 'HTTP504',
    'HTTP520', 'HTTP521', 'HTTP522', 'HTTP523', 'HTTP524',
}
RETRY_DELAY = 30
RETRY_BUDGET = 120


class FetchError(RuntimeError):
    """The upstream could not be fetched or failed its content check.

    Only this class (and RuleContentError) may fall back to last-known-good content;
    local IO bugs and programming errors must abort the run instead of hiding as flakiness.
    """

    def __init__(self, message: str, *codes: str):
        super().__init__(message)
        self.codes = codes or ('fetch',)


class RuleContentError(RuntimeError):
    """Downloaded or converted content failed validation (bad payload, suspicious shrink)."""


def snippet(text: str, limit: int = 220) -> str:
    return re.sub(r'\s+', ' ', text[:limit]).strip()


def accept_value(accept_header: str) -> str:
    return accept_header.split(':', 1)[1].strip() if ':' in accept_header else accept_header


def normalize_text(text: str) -> str:
    return text.replace('\r\n', '\n').replace('\r', '\n')


def split_top_level(line: str) -> list[str]:
    """Split a rule line on commas that are not inside a logical-rule (...) group."""
    parts: list[str] = []
    depth = 0
    current = ''
    for ch in line:
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth = max(0, depth - 1)
        if ch == ',' and depth == 0:
            parts.append(current)
            current = ''
        else:
            current += ch
    parts.append(current)
    return [part.strip() for part in parts]


def split_inline_comment(line: str) -> tuple[str, str]:
    """Split a trailing comment off a rule line.

    A marker only starts a comment at the beginning of the line or right after
    whitespace, so values such as ``https://host/path`` or ``name#frag`` are never
    truncated. Both ``#`` and ``//`` are recognised because Loon lists use both.
    """
    best = -1
    for marker in ('#', '//'):
        pos = line.find(marker)
        while pos >= 0:
            if pos == 0 or line[pos - 1] in ' \t':
                best = pos if best < 0 else min(best, pos)
                break
            pos = line.find(marker, pos + 1)
    if best < 0:
        return line.strip(), ''
    return line[:best].strip(), line[best:].strip()


def yaml_comment(comment: str) -> str:
    """Render a Loon comment as YAML comment syntax ('//' and ';' would corrupt values)."""
    if comment.startswith('//'):
        return '#' + comment[2:]
    if comment.startswith(';'):
        return '#' + comment[1:]
    return comment


def comment_line(line: str) -> str | None:
    """Return a whole-line comment normalized for YAML, or None when it is not a comment."""
    if line.startswith('#'):
        return line
    if line.startswith('//'):
        return '#' + line[2:]
    if line.startswith(';'):
        return '#' + line[1:]
    return None


def split_rule(rule: str) -> tuple[str, str]:
    pos = rule.find(',')
    if pos < 0:
        return rule.strip().upper(), ''
    return rule[:pos].strip().upper(), rule[pos + 1:].strip()


def core_rule(rule: str, depth: int = 0) -> tuple[str | None, str]:
    """Convert one Loon rule into rule-provider syntax.

    Returns ``(rule, '')`` on success, or ``(None, reason)`` when the rule cannot be
    represented safely: unsupported matcher, malformed payload, or a logical rule whose
    nested matcher is unsupported (emitting it would make the whole provider fail to load).
    """
    rule_type, rest = split_rule(rule)
    if rule_type in CORE_LOGIC_TYPES:
        if depth >= 4 or not rest or not (rest.startswith('(') and rest.endswith(')')):
            return None, f'{rule_type}(malformed)'
        items = split_top_level(rest[1:-1])
        if not items or any(not item for item in items):
            return None, f'{rule_type}(malformed)'
        converted: list[str] = []
        for item in items:
            if not (item.startswith('(') and item.endswith(')')):
                return None, f'{rule_type}(malformed)'
            sub, reason = core_rule(item[1:-1], depth + 1)
            if sub is None:
                return None, reason
            converted.append('(' + sub + ')')
        return f'{rule_type},(' + ','.join(converted) + ')', ''
    if rule_type not in CORE_ALLOWED_TYPES:
        return None, rule_type
    if rule_type in REGEX_VALUE_TYPES:
        # Regex payloads may contain commas (e.g. {2,3}); never split them.
        if not rest:
            return None, f'{rule_type}(malformed)'
        return f'{rule_type},{rest}', ''
    parts = split_top_level(rest)
    value = parts[0]
    if not value:
        return None, f'{rule_type}(malformed)'
    allowed_extras = ('no-resolve', 'src') if rule_type in CORE_NO_RESOLVE_TYPES else ()
    extras = [part.lower() for part in parts[1:] if part.lower() in allowed_extras]
    return f'{rule_type},{value}' + (',' + ','.join(extras) if extras else ''), ''


def convert_loon_to_core(text: str) -> tuple[str, dict[str, int]]:
    """Convert a Loon rule list into a Clash/OpenClash rule-provider payload.

    Loon policies (DIRECT/PROXY/...) are stripped, unsupported matcher types are dropped and
    counted, while AND/OR/NOT expressions and no-resolve options are preserved as-is.
    """
    body: list[str] = []
    dropped: dict[str, int] = {}
    seen: set[str] = set()
    for raw in normalize_text(text).splitlines():
        line = raw.strip()
        if not line:
            continue
        whole_comment = comment_line(line)
        if whole_comment is not None:
            body.append(whole_comment)
            continue
        rule, comment = split_inline_comment(line)
        converted, reason = core_rule(rule)
        if converted is None:
            dropped[reason] = dropped.get(reason, 0) + 1
            continue
        if converted.lower() in seen:
            dropped['(duplicate)'] = dropped.get('(duplicate)', 0) + 1
            continue
        seen.add(converted.lower())
        body.append('  - ' + converted + (('  ' + yaml_comment(comment)) if comment else ''))
    if not body:
        return '', dropped
    return 'payload:\n' + '\n'.join(body) + '\n', dropped


def sanitize_core_text(text: str) -> tuple[str, dict[str, int]]:
    """Drop rule types OpenClash cannot evaluate from an already-published Core payload."""
    kept: list[str] = []
    dropped: dict[str, int] = {}
    in_payload = False
    for raw in normalize_text(text).splitlines():
        line = raw.strip()
        if not line:
            continue
        whole_comment = comment_line(line)
        if whole_comment is not None:
            kept.append(whole_comment)
            continue
        if line == 'payload:':
            kept.append('payload:')
            in_payload = True
            continue
        if not line.startswith('- '):
            dropped['(non-rule)'] = dropped.get('(non-rule)', 0) + 1
            continue
        rule, comment = split_inline_comment(line[2:])
        # YAML payload entries may use a quoted scalar, unlike plain Loon lists.
        if len(rule) >= 2 and rule[0] == rule[-1] and rule[0] in ("'", '"'):
            if rule[0] == "'":
                rule = rule[1:-1].replace("''", "'")
            else:
                rule = json.loads(rule)
        converted, reason = core_rule(rule)
        if converted is None:
            dropped[reason] = dropped.get(reason, 0) + 1
            continue
        kept.append('  - ' + converted + (('  ' + yaml_comment(comment)) if comment else ''))
    if not in_payload or not any(line.startswith('  - ') for line in kept):
        return '', dropped
    return '\n'.join(kept) + '\n', dropped


def browser_headers(url: str, ua: str, accept_header: str) -> dict[str, str]:
    origin = 'https://rule.kelee.one/' if 'rule.kelee.one' in url else 'https://kelee.one/'
    return {
        'User-Agent': ua,
        'Accept': accept_value(accept_header),
        'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
        'Cache-Control': 'no-cache',
        'Pragma': 'no-cache',
        'Referer': origin,
        'Sec-Fetch-Dest': 'empty',
        'Sec-Fetch-Mode': 'cors',
        'Sec-Fetch-Site': 'same-origin',
    }


def transfer_timeout(url: str) -> int:
    # The Global list is larger than the other sources and may need longer on slow links.
    return 75 if url == LOON_REMOTE_SOURCES['Global'] else 20


def curl_once(url: str, ua: str, accept_header: str, http1: bool) -> tuple[str, str]:
    cmd = ['curl']
    if http1:
        cmd.append('--http1.1')
    cmd += [
        '-L', '--compressed', '--connect-timeout', '8', '--max-time', str(transfer_timeout(url)),
        '-A', ua,
    ]
    for key, value in browser_headers(url, ua, accept_header).items():
        if key != 'User-Agent':
            cmd += ['-H', f'{key}: {value}']
    cmd += ['-sS', '-w', '\n__CURL_META__%{http_code}|%{content_type}|%{url_effective}', url]
    r = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True)
    stdout = r.stdout or ''
    body, marker, raw_meta = stdout.rpartition('\n__CURL_META__')
    raw_meta = raw_meta.strip() if marker else ''
    status = raw_meta.partition('|')[0]
    meta = f'curl rc={r.returncode} meta={raw_meta or "missing"}'
    if r.stderr.strip():
        meta += f' stderr={snippet(r.stderr)}'
    # A failed transfer can leave a plausible prefix in stdout even after HTTP 200.
    if r.returncode != 0 or status != '200':
        codes = [f'curl{r.returncode}'] if r.returncode else []
        if status != '200' and re.fullmatch('[1-5][0-9]{2}', status):
            codes.append(f'HTTP{status}')
        raise FetchError(meta, *codes)
    return body, meta


def curl_cffi_once(url: str, ua: str, accept_header: str) -> tuple[str, str]:
    from curl_cffi import requests  # type: ignore

    headers = browser_headers(url, ua, accept_header)
    headers['User-Agent'] = BROWSER_UA
    try:
        r = requests.get(url, headers=headers, timeout=transfer_timeout(url), impersonate='chrome120')
    except Exception as exc:
        # Use the optional client's typed libcurl error, not its exception text.
        rc = getattr(exc, 'code', None)
        if isinstance(rc, int) and 0 < rc < 1000:
            raise FetchError(str(exc), f'curl{int(rc)}') from exc
        if isinstance(exc, TimeoutError):
            raise FetchError(str(exc), 'timeout') from exc
        raise
    meta = f'curl_cffi status={r.status_code} ctype={r.headers.get("content-type", "")}'
    if r.status_code != 200:
        raise FetchError(meta, f'HTTP{r.status_code}')
    return r.text, meta


def fetch_validated(url: str, ua: str, accept_header: str, validator: Callable[[str], bool], kind: str,
                    *, delayed: bool = False) -> tuple[str, str]:
    if os.environ.get('RULESYNC_FORCE_FETCH_FAIL') == '1':
        raise FetchError('forced fetch failure for fallback validation')

    errors: list[str] = []
    ua_pool = UA_POOL_CLASH if kind == 'core' else UA_POOL_LOON
    strategies: list[tuple[str, Callable[[], tuple[str, str]]]] = []

    if os.environ.get('GITHUB_ACTIONS') == 'true':
        raise FetchError('CI/remote runner is blocked by upstream CDN/Cloudflare; run from an allowed network')

    try:
        import curl_cffi  # noqa: F401
        strategies.append(('curl_cffi/chrome120', lambda: curl_cffi_once(url, BROWSER_UA, accept_header)))
    except Exception as exc:
        errors.append(f'curl_cffi unavailable: {exc.__class__.__name__}')

    for idx in range(2):
        current_ua = ua if idx == 0 else random.choice(ua_pool)
        strategies.append((f'curl-http1.1/{current_ua}', lambda u=current_ua: curl_once(url, u, accept_header, True)))
    current_ua = random.choice(ua_pool)
    strategies.append((f'curl-default/{current_ua}', lambda u=current_ua: curl_once(url, u, accept_header, False)))
    if any(host in url for host in KEELE_HOSTS):
        strategies.append((f'curl-http1.1/egern-fallback/{UA_EGERN}', lambda: curl_once(url, UA_EGERN, accept_header, True)))

    if delayed:
        # Reuse the original request and all normal validation, not the fallback chain.
        strategies = [('delayed', lambda: curl_once(url, ua, accept_header, True))]
    codes: list[str] = []
    for idx, (method, fn) in enumerate(strategies, 1):
        if idx > 1:
            time.sleep(min(3, idx * 0.5) + random.uniform(0, 0.5))
        try:
            text, meta = fn()
        except Exception as exc:
            if delayed and not isinstance(exc, (FetchError, UnicodeDecodeError)):
                raise
            codes.extend(exc.codes if isinstance(exc, FetchError) else ('fetch',))
            errors.append(f'{method}: {exc.__class__.__name__}: {exc}')
            continue
        text = normalize_text(text)
        if text.strip() and validator(text):
            return text, method
        codes.append('invalid')
        errors.append(f'{method}: invalid ({meta}) head={snippet(text)}')
    raise FetchError(' || '.join(errors[-6:]), *dict.fromkeys(codes))


def has_bad_marker(text: str) -> bool:
    head = text[:1000].lower()
    return any(x in head for x in BAD_MARKERS)


def payload_rule_lines(text: str) -> int:
    in_payload = False
    count = 0
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        if line == 'payload:':
            in_payload = True
            continue
        if in_payload and line.startswith('- '):
            count += 1
    return count


def loon_rule_lines(text: str) -> int:
    return sum(
        1
        for line in (raw.strip() for raw in text.splitlines())
        if line and not line.startswith(('#', '//', ';')) and ',' in line
    )


def looks_like_payload(text: str) -> bool:
    if has_bad_marker(text):
        return False
    if not any(line.strip() == 'payload:' for line in text.splitlines()[:80]):
        return False
    return payload_rule_lines(text) > 0


def loon_validation_error(text: str, rule_lines: int) -> str | None:
    if has_bad_marker(text) or not rule_lines:
        return 'missing loon rules or blocked html'
    # Compare only an explicit header; older and third-party lists may not have one.
    header = '\n'.join(text.split('\n', 12)[:12]).lstrip('\ufeff')
    declared = re.search(r'^[ \t]*#[ \t]*RuleCount[ \t]*[:：][ \t]*([0-9]{1,9})[ \t]*$', header, re.M)
    if declared and int(declared[1]) != rule_lines:
        return f'loon RuleCount mismatch: declared {declared[1]}, got {rule_lines}'
    return None


def looks_like_loon_rules(text: str) -> bool:
    return loon_validation_error(text, loon_rule_lines(text)) is None


def validate_text(text: str, kind: str) -> tuple[bool, dict]:
    text = normalize_text(text)
    line_count = len(text.splitlines())
    stats = {
        'bytes': len(text.encode('utf-8')),
        'lines': line_count,
        'sha256_16': sha256(text.encode('utf-8')).hexdigest()[:16],
    }
    if kind == 'core':
        stats['rule_lines'] = payload_rule_lines(text)
        ok = looks_like_payload(text)
        reason = 'ok' if ok else 'missing payload/rules or blocked html'
    else:
        stats['rule_lines'] = loon_rule_lines(text)
        err = loon_validation_error(text, stats['rule_lines'])
        ok = err is None
        reason = err or 'ok'
    stats['reason'] = reason
    return ok, stats


def existing_ok(path: Path, kind: str) -> tuple[bool, dict]:
    if not path.exists():
        return False, {'reason': 'missing'}
    try:
        text = path.read_text(encoding='utf-8')
    except Exception as exc:
        return False, {'reason': f'unreadable: {exc.__class__.__name__}'}
    return validate_text(text, kind)


def save_text(path: Path, text: str) -> None:
    """Write atomically: an interrupted run must never leave a truncated rule file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(normalize_text(text), encoding='utf-8')
    os.replace(tmp, path)


def copy_existing(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


def sync_group(
    kind: str,
    items: dict[str, str],
    out_dir: Path,
    suffix: str,
    ua: str,
    accept_header: str,
    validator: Callable[[str], bool],
    stage_root: Path,
    *,
    delayed: bool = False,
) -> dict:
    section = {'ok': [], 'failed': [], 'kept': [], 'source': {}, 'status': {}, 'checks': {}}
    stage_dir = stage_root / out_dir.relative_to(ROOT)
    for rule_name, url in items.items():
        rel = f'{out_dir.relative_to(ROOT)}/{rule_name}{suffix}'
        path = out_dir / f'{rule_name}{suffix}'
        stage_path = stage_dir / f'{rule_name}{suffix}'
        try:
            text, method = fetch_validated(url, ua, accept_header, validator, kind, delayed=delayed)
            dropped: dict[str, int] = {}
            if kind == 'core':
                text, dropped = sanitize_core_text(text)
            ok, stats = validate_text(text, kind)
            if not ok:
                raise RuleContentError(stats['reason'])
            prev_lines = 0
            if path.exists():
                try:
                    prev_lines = len(path.read_text(encoding='utf-8').splitlines())
                except Exception:
                    prev_lines = 0
            new_lines = len(text.splitlines())
            if prev_lines >= 50 and new_lines < prev_lines * 0.4:
                raise RuleContentError(
                    f'suspicious shrink: {prev_lines} -> {new_lines} lines (<40% of last good); '
                    'refusing to publish, falling back to last-known-good'
                )
            save_text(stage_path, text)
            section['ok'].append(rule_name)
            section['source'][rule_name] = {'url': url, 'method': method, 'ua': ua}
            section['status'][rule_name] = 'updated-verified'
            section['checks'][rule_name] = stats | {'path': rel, 'source': 'download', 'dropped_types': dropped}
        except (FetchError, RuleContentError) as exc:
            kept, stats = existing_ok(path, kind)
            if kept:
                copy_existing(path, stage_path)
                section['kept'].append(rule_name)
                section['source'][rule_name] = {
                    'url': url,
                    'method': 'last-known-good',
                    'ua': ua,
                    'note': 'latest fetch failed; kept existing verified file',
                }
                section['status'][rule_name] = 'kept-last-known-good'
                section['checks'][rule_name] = stats | {'path': rel, 'source': 'last-known-good'}
            else:
                section['status'][rule_name] = 'failed-no-valid-fallback'
                section['checks'][rule_name] = stats | {'path': rel, 'source': 'missing-or-invalid'}
            section['failed'].append({
                'name': rule_name,
                'path': rel,
                'url': url,
                'error': str(exc),
                'codes': exc.codes if isinstance(exc, FetchError) else ('validation',),
                'kept_last_good': kept,
            })
    return section


def sync_remote(stage_root: Path) -> dict:
    groups = {
        'loon_remote': (LOON_REMOTE_SOURCES, LOON_DIR, '.lsr', UA_LOON, 'Accept: text/plain,*/*;q=0.9', looks_like_loon_rules),
        'core': (CLASH_RULES, CORE_DIR, '.yaml', UA_CLASH, 'Accept: application/yaml,text/yaml,*/*;q=0.9', looks_like_payload),
    }
    report = {kind: sync_group(kind, *args, stage_root) for kind, args in groups.items()}
    pending = [(kind, row) for kind in groups for row in report[kind]['failed']
               if row['codes'] and set(row['codes']) <= TRANSIENT_CODES]
    if not pending:
        return report

    # One shared cooldown. Keep the already verified fallback if out of time.
    time.sleep(RETRY_DELAY)
    deadline = time.monotonic() + RETRY_BUDGET
    retries = report['delayed'] = []
    for kind, row in pending:
        name, url = row['name'], row['url']
        item = {'kind': kind, 'name': name, 'codes': row['codes'], 'result': 'budget'}
        retries.append(item)
        if time.monotonic() + transfer_timeout(url) > deadline:
            continue
        outcome = sync_group(kind, {name: url}, *groups[kind][1:], stage_root, delayed=True)
        item['result'] = 'recovered' if outcome['ok'] else 'failed'
        # Replace exactly one result, including its fallback and validation metadata.
        section = report[kind]
        section['failed'].remove(row)
        if row['kept_last_good']:
            section['kept'].remove(name)
        for key in ('ok', 'failed', 'kept'):
            section[key].extend(outcome[key])
        for key in ('source', 'status', 'checks'):
            section[key].pop(name, None)
            section[key].update(outcome[key])
    return report


def sync_derived_core(mapping: dict[str, str], core_section: dict, stage_root: Path) -> None:
    """Build Core files from the already-fetched Loon list, keeping the pair semantically aligned."""
    for core_name, loon_name in mapping.items():
        rel = f'upstream/core/{core_name}.yaml'
        stage_path = stage_root / rel
        path = CORE_DIR / f'{core_name}.yaml'
        loon_stage = stage_root / 'upstream' / 'loon' / f'{loon_name}.lsr'
        try:
            if not loon_stage.exists():
                raise RuleContentError(f'loon source {loon_name} unavailable in this run')
            text, dropped = convert_loon_to_core(loon_stage.read_text(encoding='utf-8'))
            ok, stats = validate_text(text, 'core')
            if not ok:
                raise RuleContentError(f'converted core invalid: {stats["reason"]}')
            prev_lines = 0
            if path.exists():
                try:
                    prev_lines = len(path.read_text(encoding='utf-8').splitlines())
                except Exception:
                    prev_lines = 0
            new_lines = len(text.splitlines())
            if prev_lines >= 50 and new_lines < prev_lines * 0.4:
                raise RuleContentError(
                    f'suspicious shrink: {prev_lines} -> {new_lines} lines (<40% of last good); '
                    'refusing to publish, falling back to last-known-good'
                )
            save_text(stage_path, text)
            core_section['ok'].append(core_name)
            core_section['source'][core_name] = {
                'url': LOON_REMOTE_SOURCES.get(loon_name, ''),
                'method': 'loon->core conversion',
                'loon': loon_name,
            }
            core_section['status'][core_name] = 'updated-verified'
            core_section['checks'][core_name] = stats | {
                'path': rel,
                'source': 'converted-from-loon',
                'loon': loon_name,
                'dropped_types': dropped,
            }
        except (FetchError, RuleContentError) as exc:
            kept, stats = existing_ok(path, 'core')
            if kept:
                copy_existing(path, stage_path)
                core_section['kept'].append(core_name)
                core_section['source'][core_name] = {
                    'url': LOON_REMOTE_SOURCES.get(loon_name, ''),
                    'method': 'last-known-good',
                    'loon': loon_name,
                    'note': 'conversion failed; kept existing verified file',
                }
                core_section['status'][core_name] = 'kept-last-known-good'
                core_section['checks'][core_name] = stats | {'path': rel, 'source': 'last-known-good', 'loon': loon_name}
            else:
                core_section['status'][core_name] = 'failed-no-valid-fallback'
                core_section['checks'][core_name] = stats | {'path': rel, 'source': 'missing-or-invalid'}
            core_section['failed'].append({
                'name': core_name,
                'path': rel,
                'url': LOON_REMOTE_SOURCES.get(loon_name, ''),
                'loon': loon_name,
                'error': str(exc),
                'kept_last_good': kept,
            })


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def publish_stage(stage_root: Path) -> list[str]:
    """Publish staged files and prune anything no longer in the manifest."""
    pruned: list[str] = []
    core_expected = {**dict.fromkeys(CLASH_RULES), **dict.fromkeys(CORE_FROM_LOON)}
    for rel, items, suffix in (
        ('upstream/core', core_expected, '.yaml'),
        ('upstream/loon', LOON_REMOTE_SOURCES, '.lsr'),
    ):
        src_dir = stage_root / rel
        dst_dir = ROOT / rel
        if not src_dir.exists():
            continue
        for src in src_dir.rglob('*'):
            if not src.is_file():
                continue
            dst = dst_dir / src.relative_to(src_dir)
            dst.parent.mkdir(parents=True, exist_ok=True)
            tmp = dst.with_name(dst.name + '.tmp')
            shutil.copy2(src, tmp)
            os.replace(tmp, dst)
        expected = {f'{name}{suffix}' for name in items}
        for existing in sorted(dst_dir.iterdir()):
            if existing.is_file() and existing.name not in expected:
                existing.unlink()
                pruned.append(f'{rel}/{existing.name}')
    return pruned


def failure_digest(report: dict) -> str:
    """Bounded log detail: use manifest labels and codes, never raw errors or URLs."""
    groups: dict[str, list[str]] = {}
    for label, key, sources in (('Core', 'core', CLASH_RULES), ('Loon', 'loon_remote', LOON_REMOTE_SOURCES)):
        for row in report[key]['failed']:
            name = row['name']
            if key == 'core' and name in CORE_FROM_LOON:
                host, reason = 'derived', 'conversion'
            else:
                host = urlsplit(sources.get(name, '')).hostname or 'other'
                reason = '/'.join(c for c in row.get('codes', ())
                                  if re.fullmatch(r'HTTP[0-9]{3}|curl[0-9]{1,3}|timeout|invalid|validation|fetch', c)) or 'unknown'
            groups.setdefault(f'{label} {host} {reason}', []).append(name if host != 'other' else '?')
    text = '; '.join(f'{tag} x{len(names)}: {",".join(names)}' for tag, names in groups.items())
    return text if len(text) <= 720 else text[:717] + '...'


def summarize(report: dict) -> dict:
    core = report['core']
    loon = report['loon_remote']
    hard_failed = [x for x in core['failed'] + loon['failed'] if not x.get('kept_last_good')]
    return {
        'core_ok': len(core['ok']),
        'core_failed': len(core['failed']),
        'core_kept': len(core['kept']),
        'loon_ok': len(loon['ok']),
        'loon_failed': len(loon['failed']),
        'loon_kept': len(loon['kept']),
        'hard_failed': len(hard_failed),
    }


def check_existing() -> int:
    core_expected = {**dict.fromkeys(CLASH_RULES), **dict.fromkeys(CORE_FROM_LOON)}
    groups = [
        ('core', core_expected, CORE_DIR, '.yaml'),
        ('loon_remote', LOON_REMOTE_SOURCES, LOON_DIR, '.lsr'),
    ]
    report = {'meta': {'mode': 'check-existing'}, 'core': {'checks': {}}, 'loon_remote': {'checks': {}}}
    failed = []
    for kind, items, out_dir, suffix in groups:
        for rule_name in items:
            path = out_dir / f'{rule_name}{suffix}'
            ok, stats = existing_ok(path, kind)
            rel = f'{out_dir.relative_to(ROOT)}/{rule_name}{suffix}'
            report[kind]['checks'][rule_name] = stats | {'path': rel, 'valid': ok}
            if not ok:
                failed.append(rel)
    summary = {
        'mode': 'check-existing',
        'expected_core': len(core_expected),
        'expected_loon': len(LOON_REMOTE_SOURCES),
        'failed': len(failed),
        'failed_paths': failed[:20],
    }
    print(json.dumps(summary, ensure_ascii=False))
    return 1 if failed else 0


def main() -> int:
    parser = argparse.ArgumentParser(description='Synchronize verified upstream rule files.')
    parser.add_argument('--allow-kept', action='store_true', help='accept verified last-known-good files when latest fetch fails')
    parser.add_argument('--check-existing', action='store_true', help='validate currently published files without network access')
    args = parser.parse_args()

    if args.check_existing:
        return check_existing()

    allow_kept = args.allow_kept or os.environ.get('ALLOW_KEPT_ON_FAIL') == '1'
    with tempfile.TemporaryDirectory(prefix='profiles-upstream-') as tmp:
        stage_root = Path(tmp)
        report = {
            'meta': {
                'note': 'ok=downloaded this run; kept=verified last-known-good fallback; publish happens only after all expected files pass validation',
                'expected_core': len(CLASH_RULES) + len(CORE_FROM_LOON),
                'expected_loon': len(LOON_REMOTE_SOURCES),
                'allow_kept': allow_kept,
                'schedule_hint': 'external scheduler; run upstream/scripts/local_sync_and_push.py',
            }
        }
        report.update(sync_remote(stage_root))
        if 'delayed' in report:
            results = [item['result'] for item in report['delayed']]
            print(f"[retry] recovered={results.count('recovered')} failed={results.count('failed')} skipped={results.count('budget')}")
        sync_derived_core(CORE_FROM_LOON, report['core'], stage_root)
        summary = summarize(report)
        print(json.dumps(summary, ensure_ascii=False))

        failed_count = summary['core_failed'] + summary['loon_failed']
        if summary['hard_failed'] or (failed_count and not allow_kept):
            write_json(FAILED_REPORT_PATH, report)
            print('[sources]', failure_digest(report), file=sys.stderr)
            print(f'upstream sync did not pass gate; published files unchanged; diagnostics: {FAILED_REPORT_PATH}', file=sys.stderr)
            return 1

        pruned = publish_stage(stage_root)
        if pruned:
            print('pruned stale upstream files: ' + ', '.join(pruned))
        write_json(REPORT_PATH, report)
        if FAILED_REPORT_PATH.exists():
            FAILED_REPORT_PATH.unlink()
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
