import os as _o, sys as _s; _s.path.insert(0, _o.path.dirname(_o.path.dirname(_o.path.abspath(__file__)))); import tests  # tmux guard also when run alone
import json, os, re, shutil, subprocess, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGE = os.path.join(ROOT, 'share', 'office', 'artifacts.html')


@unittest.skipUnless(shutil.which('node'), 'needs node')
class DocsDayHeads(unittest.TestCase):
    # QA 12-20: rows in list order (not by time) opened a 2nd 'today' group
    def test_each_day_head_once_newest_first(self):
        src = open(PAGE, encoding='utf-8').read()
        m = re.search(r'^function dayGroups\(.*?^}\n', src, re.S | re.M)
        self.assertIsNotNone(m, 'dayGroups missing in artifacts.html')
        rows = [{'at': 100}, {'at': 300}, {'at': 50}, {'at': 310}, {'at': 120}]
        js = m.group(0) + (
            'const day = p => p.at >= 300 ? "today" : p.at >= 100 ? "yesterday" : "old";'
            'console.log(JSON.stringify(dayGroups(%s, day)));' % json.dumps(rows))
        out = json.loads(subprocess.run(['node', '-e', js], capture_output=True, text=True, check=True).stdout)
        self.assertEqual([r['at'] for r in out], [310, 300, 120, 100, 50])
        heads = [r['head'] for r in out if r['head']]
        self.assertEqual(heads, ['today', 'yesterday', 'old'])
        self.assertEqual([r['n'] for r in out if r['head']], [2, 2, 1])


if __name__ == '__main__':
    unittest.main()
