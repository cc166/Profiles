#!/usr/bin/env python3
"""Regression tests for the upstream rule sync.

Run from the repository root:  python -m unittest discover -s tests -v
"""

from __future__ import annotations

import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'upstream' / 'scripts'
sys.path.insert(0, str(SCRIPTS))

import sync_upstream_rules as sync  # noqa: E402


class ConversionTest(unittest.TestCase):
    def convert(self, text: str) -> tuple[str, dict]:
        return sync.convert_loon_to_core(text + '\n')

    def test_inline_slash_comment_keeps_no_resolve(self):
        out, dropped = self.convert('IP-CIDR,10.0.0.0/8,no-resolve // lan')
        self.assertEqual(out, 'payload:\n  - IP-CIDR,10.0.0.0/8,no-resolve  # lan\n')
        self.assertEqual(dropped, {})

    def test_inline_hash_comment_only_after_whitespace(self):
        out, _ = self.convert('DOMAIN-SUFFIX,foo.com#frag')
        self.assertIn('DOMAIN-SUFFIX,foo.com#frag', out)

    def test_regex_value_with_commas_is_not_truncated(self):
        out, _ = self.convert(r'DOMAIN-REGEX,^cdn[0-9]{2,3}\.example\.com$')
        self.assertIn(r'DOMAIN-REGEX,^cdn[0-9]{2,3}\.example\.com$', out)

    def test_whole_line_slash_comment_becomes_yaml_comment(self):
        out, _ = self.convert('// note\nDOMAIN,example.com')
        self.assertEqual(out, 'payload:\n# note\n  - DOMAIN,example.com\n')

    def test_logic_spacing_normalized(self):
        out, _ = self.convert('AND, ((GEOIP, CN), (DOMAIN, pitaya.bytedance.com))')
        self.assertEqual(out, 'payload:\n  - AND,((GEOIP,CN),(DOMAIN,pitaya.bytedance.com))\n')

    def test_nested_not_preserved(self):
        out, _ = self.convert('AND,((NOT,((DOMAIN-SUFFIX,a.com))),(DOMAIN-KEYWORD,b))')
        self.assertIn('AND,((NOT,((DOMAIN-SUFFIX,a.com))),(DOMAIN-KEYWORD,b))', out)

    def test_unsupported_nested_matcher_drops_whole_rule(self):
        out, dropped = self.convert('AND,((DOMAIN-KEYWORD,x),(PROTOCOL,TCP))')
        self.assertEqual(out, '')
        self.assertIn('PROTOCOL', dropped)

    def test_match_is_not_a_provider_rule(self):
        out, dropped = self.convert('MATCH,DIRECT')
        self.assertEqual(out, '')
        self.assertIn('MATCH', dropped)

    def test_malformed_logic_is_dropped(self):
        out, dropped = self.convert('AND,((DOMAIN-KEYWORD,x)')
        self.assertEqual(out, '')
        self.assertIn('AND(malformed)', dropped)

    def test_duplicate_rules_are_counted(self):
        out, dropped = self.convert('DOMAIN,a.com\nDOMAIN,a.com')
        self.assertEqual(out.count('- DOMAIN,a.com'), 1)
        self.assertEqual(dropped.get('(duplicate)'), 1)


class PublishedFilesTest(unittest.TestCase):
    """The committed products must stay reproducible from their sources."""

    def test_derived_core_matches_committed_files(self):
        for core_name, loon_name in sync.CORE_FROM_LOON.items():
            with self.subTest(core=core_name):
                source = (sync.LOON_DIR / f'{loon_name}.lsr').read_text(encoding='utf-8')
                published = (sync.CORE_DIR / f'{core_name}.yaml').read_text(encoding='utf-8')
                converted, _ = sync.convert_loon_to_core(source)
                self.assertEqual(converted, published)

    def test_sanitize_is_idempotent_on_committed_core(self):
        files = sorted(sync.CORE_DIR.glob('*.yaml'))
        self.assertTrue(files)
        for path in files:
            with self.subTest(file=path.name):
                text = path.read_text(encoding='utf-8')
                sanitized, _ = sync.sanitize_core_text(text)
                self.assertEqual(sanitized, text)

    def test_check_existing_passes(self):
        self.assertEqual(sync.check_existing(), 0)


class FallbackScopeTest(unittest.TestCase):
    """Only upstream failures may fall back; local errors must abort."""

    def _run_sync_group(self, side_effect):
        original = sync.fetch_validated
        sync.fetch_validated = side_effect
        try:
            with tempfile.TemporaryDirectory() as tmp:
                stage = Path(tmp)
                return sync.sync_group(
                    'loon_remote', {'AI': 'https://example.invalid/AI.lsr'},
                    sync.LOON_DIR, '.lsr', 'ua', 'Accept: */*',
                    sync.looks_like_loon_rules, stage,
                )
        finally:
            sync.fetch_validated = original

    def test_fetch_error_falls_back_to_committed_file(self):
        def boom(*_args, **_kwargs):
            raise sync.FetchError('upstream down')

        section = self._run_sync_group(boom)
        self.assertEqual(section['kept'], ['AI'])
        self.assertEqual(section['ok'], [])

    def test_local_error_is_not_swallowed(self):
        def boom(*_args, **_kwargs):
            raise OSError('disk full')

        with self.assertRaises(OSError):
            self._run_sync_group(boom)


class DownloadIntegrityTest(unittest.TestCase):
    url = 'https://example.invalid/rules.lsr'
    complete = '# RuleCount：2\nDOMAIN,one.example\nDOMAIN,two.example'

    def test_curl_rejects_200_with_failed_transport(self):
        from unittest.mock import patch

        for code in (18, 28, 35, 56):
            with self.subTest(exitcode=code):
                result = sync.subprocess.CompletedProcess(
                    ['curl'], code, self.complete + '\n__CURL_META__200|text/plain|' + self.url, 'partial transfer',
                )
                with patch.object(sync.subprocess, 'run', return_value=result):
                    with self.assertRaisesRegex(sync.FetchError, f'rc={code}'):
                        sync.curl_once(self.url, 'ua', 'Accept: */*', True)

    def test_curl_requires_full_http_response(self):
        from unittest.mock import patch

        for status in ('206', '403', '500', ''):
            with self.subTest(status=status):
                stdout = self.complete + ('\n__CURL_META__' + status + '|text/plain|' + self.url if status else '')
                result = sync.subprocess.CompletedProcess(['curl'], 0, stdout, '')
                with patch.object(sync.subprocess, 'run', return_value=result):
                    with self.assertRaises(sync.FetchError):
                        sync.curl_once(self.url, 'ua', 'Accept: */*', True)

    def test_curl_preserves_complete_body_without_final_newline(self):
        from unittest.mock import patch

        result = sync.subprocess.CompletedProcess(
            ['curl'], 0, self.complete + '\n__CURL_META__200|text/plain|' + self.url, '',
        )
        with patch.object(sync.subprocess, 'run', return_value=result):
            body, _ = sync.curl_once(self.url, 'ua', 'Accept: */*', True)
        self.assertEqual(body, self.complete)

    def test_extra_download_time_is_scoped_to_global(self):
        from unittest.mock import patch

        for url, timeout in ((sync.LOON_REMOTE_SOURCES['Global'], '75'), (self.url, '20')):
            result = sync.subprocess.CompletedProcess(
                ['curl'], 0, self.complete + '\n__CURL_META__200|text/plain|' + url, '',
            )
            with patch.object(sync.subprocess, 'run', return_value=result) as call:
                sync.curl_once(url, 'ua', 'Accept: */*', True)
            args = call.call_args.args[0]
            self.assertEqual(args[args.index('--max-time') + 1], timeout)

    def test_curl_cffi_rejects_partial_http_response(self):
        from types import SimpleNamespace
        from unittest.mock import patch

        resp = SimpleNamespace(status_code=206, headers={'content-type': 'text/plain'}, text=self.complete)
        cffi = SimpleNamespace(requests=SimpleNamespace(get=lambda *_args, **_kwargs: resp))
        with patch.dict(sys.modules, {'curl_cffi': cffi}):
            with self.assertRaisesRegex(sync.FetchError, 'status=206'):
                sync.curl_cffi_once(self.url, 'ua', 'Accept: */*')
            resp.status_code = 200
            self.assertEqual(sync.curl_cffi_once(self.url, 'ua', 'Accept: */*')[0], self.complete)

    def test_loon_declared_count_rejects_truncated_200_body_and_fallback(self):
        truncated = '# RuleCount：2\nDOMAIN,one.example\nDOMAI'
        self.assertFalse(sync.looks_like_loon_rules(truncated))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'rules.lsr'
            path.write_text(truncated, encoding='utf-8')
            ok, stats = sync.existing_ok(path, 'loon_remote')
        self.assertFalse(ok)
        self.assertIn('declared 2', stats['reason'])

    def test_loon_matching_count_and_legacy_headerless_lists_pass(self):
        for text in (self.complete, self.complete.replace('：', ':').replace('\n', '\r\n'), 'DOMAIN,one.example'):
            with self.subTest(text=text):
                self.assertTrue(sync.looks_like_loon_rules(sync.normalize_text(text)))

    def test_fetch_retries_after_short_200_then_returns_complete(self):
        from unittest.mock import patch

        truncated = '# RuleCount：2\nDOMAIN,one.example\nDO'
        with (
            patch.dict(sys.modules, {'curl_cffi': None}),
            patch.dict(sync.os.environ, {'GITHUB_ACTIONS': 'false', 'RULESYNC_FORCE_FETCH_FAIL': '0'}),
            patch.object(sync.time, 'sleep'),
            patch.object(sync, 'curl_once', side_effect=[(truncated, 'HTTP 200'), (self.complete, 'HTTP 200')]) as curl,
        ):
            body, _ = sync.fetch_validated(self.url, 'ua', 'Accept: */*', sync.looks_like_loon_rules, 'loon_remote')
        self.assertEqual(body, self.complete)
        self.assertEqual(curl.call_count, 2)


if __name__ == '__main__':
    unittest.main()
