"""패리티 테스트가 읽는 웹 페이지 조립 원문.

page.html은 셸만 담고 CSS는 web/page.css, JS는 web/page_*.js에 나뉘어 있다.
서버가 tui_page.build_page_source()로 조립해 서빙하는 것과 같은 텍스트를 돌려준다.
"""
import sys
from pathlib import Path

TRAY = Path(__file__).resolve().parent.parent
if str(TRAY) not in sys.path:
    sys.path.insert(0, str(TRAY))

import web.tui_page as tui_page  # noqa: E402


def page_source():
    return tui_page.build_page_source()
