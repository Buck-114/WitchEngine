"""Import boundary test with UI imports forbidden, not just dummy SDL."""
import subprocess
import sys
import unittest
from pathlib import Path


class HeadlessModesTests(unittest.TestCase):
    def test_all_factories_without_ui(self):
        code = '''
import importlib.abc
import json
import sys
class NoUI(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == 'pygame' or fullname.startswith(('pygame.', 'game.')) or fullname == 'game' or '.pygame' in fullname:
            raise AssertionError('UI dependency: ' + fullname)
sys.meta_path.insert(0, NoUI())
from modes.registry import FACTORIES, create_session
from modes.protocol import Command
for name in FACTORIES:
    session = create_session(name, seed=2)
    json.dumps(session.snapshot())
    if name == 'fool_journey':
        command = Command('tick', {'dt': .05, 'held': ['fire']})
    elif name == 'witch':
        command = Command('ai_pick')
    else:
        command = Command('pick', {'position': 1})
    json.dumps(session.dispatch(command).to_dict())
assert 'pygame' not in sys.modules
'''
        completed = subprocess.run([sys.executable, '-B', '-c', code],
                                   cwd=Path(__file__).resolve().parents[1],
                                   check=False)
        self.assertEqual(completed.returncode, 0)


if __name__ == '__main__':
    unittest.main()
