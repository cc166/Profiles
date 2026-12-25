"""Offline checks for delayed fetches and bounded diagnostics."""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'upstream' / 'scripts'))
import sync_upstream_rules as sync  # noqa: E402


class RetryTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        self.stage = root / 'stage'
        loon_dir, core_dir = root / 'upstream/loon', root / 'upstream/core'
        loon_dir.mkdir(parents=True)
        core_dir.mkdir()
        (loon_dir / 'AI.lsr').write_text('DOMAIN,old.example\n')
        (loon_dir / 'Global.lsr').write_text('DOMAIN,global.example\n')
        (core_dir / 'LAN.yaml').write_text('payload:\n  - DOMAIN,lan.example\n')
        self.loon = sync.LOON_REMOTE_SOURCES['AI']
        self.core = sync.CLASH_RULES['LAN']
        for p in (
            patch.object(sync, 'ROOT', root),
            patch.object(sync, 'LOON_DIR', loon_dir),
            patch.object(sync, 'CORE_DIR', core_dir),
            patch.dict(sys.modules, {'curl_cffi': None}),
            patch.dict(sync.os.environ, {'GITHUB_ACTIONS': 'false', 'RULESYNC_FORCE_FETCH_FAIL': '0'}),
            patch.object(sync, 'LOON_REMOTE_SOURCES', {'AI': self.loon, 'Global': sync.LOON_REMOTE_SOURCES['Global']}),
            patch.object(sync, 'CLASH_RULES', {'LAN': self.core}),
            patch.object(sync.time, 'sleep'),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.sleep = sync.time.sleep

    def run_group(self, replies):
        calls = []

        def fake(url, *_):
            calls.append(url)
            if url.endswith('Global.lsr'):
                return (sync.LOON_DIR / 'Global.lsr').read_text(), '200'
            result = replies[url].pop(0)
            if isinstance(result, Exception):
                raise result
            return result, '200'

        with patch.object(sync, 'curl_once', side_effect=fake):
            report = sync.sync_remote(self.stage)
        self.assertEqual(calls.count(sync.LOON_REMOTE_SOURCES['Global']), 1)
        for url, items in replies.items():
            self.assertFalse(items)
            self.assertLessEqual(calls.count(url), 5)
        return report

    def test_one_cooldown_recovers_both_groups_before_conversion(self):
        first = sync.FetchError('timeout', 'curl28')
        fresh = 'DOMAIN,new.example\n'
        report = self.run_group({self.loon: [first] * 4 + [fresh],
                                 self.core: [sync.FetchError('gateway', 'HTTP502')] * 4 + [
                                     (sync.CORE_DIR / 'LAN.yaml').read_text()]})
        self.assertEqual(sum(call.args == (sync.RETRY_DELAY,) for call in self.sleep.call_args_list), 1)
        self.assertEqual([r['result'] for r in report['delayed']], ['recovered', 'recovered'])
        sync.sync_derived_core({'AI': 'AI'}, report['core'], self.stage)
        for key in ('core', 'loon_remote'):
            self.assertEqual(report[key]['kept'], [])
            self.assertEqual(report[key]['failed'], [])
            self.assertEqual(len(set(report[key]['ok'])), 2)
        self.assertEqual(report['loon_remote']['source']['AI']['method'], 'delayed')
        self.assertEqual((self.stage / 'upstream/core/AI.yaml').read_text(), sync.convert_loon_to_core(fresh)[0])

    def test_no_delayed_request_on_mixed_or_persistent_failures(self):
        for reason in ('HTTP403', 'HTTP404', 'HTTP429', 'curl60', 'fetch', 'invalid'):
            with self.subTest(reason=reason):
                fail = sync.FetchError('curl rc=28 meta=503', reason)
                report = self.run_group({self.loon: [sync.FetchError('timeout', 'curl28')] * 3 + [fail],
                                         self.core: [sync.FetchError('denied', 'HTTP403')] * 4})
                self.assertNotIn('delayed', report)
                self.assertEqual(report['loon_remote']['kept'], ['AI'])
                self.assertEqual(report['core']['kept'], ['LAN'])

    def test_invalid_retry_keeps_verified_copy_and_no_duplicate_failure(self):
        timeout = sync.FetchError('broken', 'curl56')
        report = self.run_group({self.loon: [timeout] * 4 + ['# RuleCount: 2\nDOMAIN,partial.example'],
                                 self.core: [timeout] * 5})
        self.assertEqual([r['result'] for r in report['delayed']], ['failed', 'failed'])
        self.assertEqual(report['loon_remote']['failed'][0]['codes'], ('invalid',))
        for key in ('core', 'loon_remote'):
            self.assertEqual(len(report[key]['failed']), 1)
            self.assertEqual(len(report[key]['kept']), 1)
        self.assertEqual((self.stage / 'upstream/loon/AI.lsr').read_bytes(), (sync.LOON_DIR / 'AI.lsr').read_bytes())

    def test_budget_skips_without_losing_fallback_or_attempting_again(self):
        with patch.object(sync, 'RETRY_BUDGET', 0):
            report = self.run_group({url: [sync.FetchError('timeout', 'curl28')] * 4 for url in (self.loon, self.core)})
        self.assertEqual([r['result'] for r in report['delayed']], ['budget', 'budget'])
        self.assertEqual(sync.summarize(report)['hard_failed'], 0)
        self.assertEqual(report['core']['kept'], ['LAN'])
        self.assertEqual(report['loon_remote']['kept'], ['AI'])

    def test_codes_use_transport_and_http_metadata_only(self):
        for rc, status, code in ((28, '200', 'curl28'), (6, '000', 'curl6'), (0, '503', 'HTTP503'),
                                 (0, '403', 'HTTP403'), (60, '000', 'curl60')):
            with self.subTest(rc=rc, status=status):
                body = 'curl rc=7 meta=502\n__CURL_META__' + status + '|text/plain|' + self.loon
                result = sync.subprocess.CompletedProcess(['curl'], rc, body, 'curl rc=7 meta=502')
                with patch.object(sync.subprocess, 'run', return_value=result), self.assertRaises(sync.FetchError) as e:
                    sync.curl_once(self.loon, 'ua', 'Accept: */*', True)
                self.assertEqual(e.exception.codes, (code,))

    def test_http_refusal_and_transport_error_are_both_preserved(self):
        result = sync.subprocess.CompletedProcess(['curl'], 28, '\n__CURL_META__403|text/plain|' + self.loon, '')
        with patch.object(sync.subprocess, 'run', return_value=result), self.assertRaises(sync.FetchError) as e:
            sync.curl_once(self.loon, 'ua', 'Accept: */*', True)
        self.assertEqual(e.exception.codes, ('curl28', 'HTTP403'))
        self.assertFalse(set(e.exception.codes) <= sync.TRANSIENT_CODES)

    def test_optional_client_timeout_and_transient_http_can_recover(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        for error in (TimeoutError('timeout'), OSError('transfer')):
            if not isinstance(error, TimeoutError):
                error.code = 56
            client = SimpleNamespace(requests=SimpleNamespace(get=Mock(side_effect=error)))
            with self.subTest(error=error), patch.dict(sys.modules, {'curl_cffi': client}):
                report = self.run_group({self.loon: [sync.FetchError('service', 'HTTP503')] * 4 + ['DOMAIN,new.example'],
                                         self.core: ['payload:\n  - DOMAIN,lan.example']})
                self.assertEqual(report['delayed'][0]['result'], 'recovered')
                self.assertEqual(client.requests.get.call_count, 3)

    def test_digest_excludes_raw_details_and_bounds_output(self):
        row = {'name': 'AI', 'url': 'https://private.invalid/path?q=hidden', 'error': 'raw\ntext',
               'codes': ['HTTP503', 'curl28', 'untrusted\ndata']}
        report = {'core': {'failed': []}, 'loon_remote': {'failed': [row]}}
        self.assertEqual(sync.failure_digest(report), 'Loon kelee.one HTTP503/curl28 x1: AI')
        report['loon_remote']['failed'] *= 500
        self.assertLessEqual(len(sync.failure_digest(report)), 720)
