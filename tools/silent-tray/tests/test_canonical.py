import pathlib, re, unittest
ROOT = pathlib.Path(__file__).resolve().parent.parent
class CanonicalTest(unittest.TestCase):
    def test_no_hardcoded_monitor_port(self):
        bad=[]
        for p in ROOT.rglob('*'):
            if p.suffix in ('.py','.ps1','.js','.html') and 'tests' not in p.parts:
                if '8777' in p.read_text(encoding='utf-8',errors='ignore') and p.name!='core.py':
                    bad.append(str(p.relative_to(ROOT)))
        self.assertEqual(bad, [])
    def test_web_tabs_generated(self):
        html=(ROOT/'web/page.html').read_text(encoding='utf-8')
        self.assertIn('__VIEW_TABS__', html)
        self.assertNotIn('data-view="services"', html)
if __name__=='__main__': unittest.main()
