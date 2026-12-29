#!/usr/bin/env python3
"""KakaoTalk for Windows read-only backend for control-chat-ui.

Adapted from agent-kakao by seunggabi (MIT License):
https://github.com/seunggabi/agent-kakao
including the KakaoTalk 26.11 fixes from fork s1len7/agent-kakao
branch fix/kakaotalk-26.11-main (edit control class RICHEDIT50W -> Edit,
chip bar position). Only the read path is ported: find the main window,
search the chat list, open a room, copy its messages with Ctrl+A/Ctrl+C
and parse the copied text. Sending is not implemented.

Worker protocol (same as control_chat_ui.ps1): argv[1] is a request JSON
file {action, profile, result_file, count, room}; the result JSON is
written to result_file. Actions: status, inspect, read. send is refused.
"""

import ctypes
import json
import re
import sys
import time
from ctypes import wintypes as w
from pathlib import Path

CHAT_CLASS = "EVA_Window_Dblclk"
LIST_CLASS = "EVA_VH_ListControl_Dblclk"
EDIT_CLASSES = ("RICHEDIT50W", "Edit")  # 26.11 renamed the edit class to plain Edit
MAIN_TITLES = ("카카오톡", "KakaoTalk")
CHAT_PANEL_ID, SEARCH_EDIT_ID, ROOM_LIST_ID = 1150, 100, 1003
ROW_FIRST_Y, ROW_HEIGHT, MAX_ROWS_TRIED = 36, 72, 5
SEND_TIMEOUT_MS = 15_000
# 창 반응 대기 시간(초). 느린 장비에서는 이 값들만 키우면 된다.
WAIT_TINY = 0.03
WAIT_SHORT = 0.05
WAIT_MEDIUM = 0.2
WAIT_LONG = 0.25
WAIT_WINDOW = 0.6

MSG_RE = re.compile(r"^\[(.+?)\]\s*\[((?:오전|오후|AM|PM)?\s*\d{1,2}:\d{2})\]\s?(.*)$")
DATE_RE = re.compile(r"^-*\s*(\d{4}년\s*\d{1,2}월\s*\d{1,2}일)(?:\s*\S+요일)?\s*-*$")


class KakaoError(Exception):
    def __init__(self, code, detail=""):
        super().__init__(detail or code)
        self.code = code
        self.detail = detail


def parse_messages(raw):
    """Parse KakaoTalk's Ctrl+A/Ctrl+C text into message dicts (untrusted text)."""
    messages, date, current = [], "", None
    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        stripped = line.strip()
        if m := DATE_RE.match(stripped):
            date, current = m[1], None
        elif m := MSG_RE.match(stripped):
            current = {"date": date, "time": m[2].strip(), "sender": m[1], "text": m[3]}
            messages.append(current)
        elif current is not None and stripped:
            current["text"] += "\n" + stripped
    return messages


def format_messages(messages):
    return [
        f"[{m['sender']}] [{m['time']}] {m['text']}".strip() for m in messages
    ]


def resolve_room(profile, room):
    """Map an alias or exact title to an allowlisted room title, else None."""
    rooms = profile.get("rooms") or []
    for entry in rooms:
        if room in (entry.get("alias"), entry.get("title")):
            return entry.get("title")
    return None


class Win32:
    WM_SETTEXT = 0x000C
    WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
    VK_CONTROL, CF_UNICODETEXT = 0x11, 13

    def __init__(self):
        self.u = u = ctypes.WinDLL("user32", use_last_error=True)
        self.k = k = ctypes.WinDLL("kernel32", use_last_error=True)
        self.enum_proc = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
        u.EnumWindows.argtypes = [self.enum_proc, w.LPARAM]
        u.EnumChildWindows.argtypes = [w.HWND, self.enum_proc, w.LPARAM]
        u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
        u.IsWindowVisible.argtypes = [w.HWND]
        u.IsWindow.argtypes = [w.HWND]
        u.GetWindowRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
        u.FindWindowW.argtypes = [w.LPCWSTR, w.LPCWSTR]
        u.FindWindowW.restype = w.HWND
        u.GetParent.argtypes = [w.HWND]
        u.GetParent.restype = w.HWND
        u.GetDlgCtrlID.argtypes = [w.HWND]
        u.GetClientRect.argtypes = [w.HWND, ctypes.POINTER(w.RECT)]
        u.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
        u.IsIconic.argtypes = [w.HWND]
        u.GetForegroundWindow.restype = w.HWND
        u.SetForegroundWindow.argtypes = [w.HWND]
        u.SetFocus.argtypes = [w.HWND]
        u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
        u.AttachThreadInput.argtypes = [w.DWORD, w.DWORD, w.BOOL]
        u.GetKeyboardState.argtypes = [ctypes.POINTER(ctypes.c_ubyte)]
        u.SetKeyboardState.argtypes = [ctypes.POINTER(ctypes.c_ubyte)]
        u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        u.SendMessageTimeoutW.argtypes = [
            w.HWND, w.UINT, w.WPARAM, w.LPARAM, w.UINT, w.UINT,
            ctypes.POINTER(ctypes.c_size_t),
        ]
        u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
        u.OpenClipboard.argtypes = [w.HWND]
        u.GetClipboardData.argtypes = [w.UINT]
        u.GetClipboardData.restype = w.HANDLE
        u.SetClipboardData.argtypes = [w.UINT, w.HANDLE]
        u.SetClipboardData.restype = w.HANDLE
        u.IsClipboardFormatAvailable.argtypes = [w.UINT]
        u.CloseClipboard.argtypes = []
        u.CloseClipboard.restype = w.BOOL
        u.EmptyClipboard.argtypes = []
        u.EmptyClipboard.restype = w.BOOL
        u.CountClipboardFormats.argtypes = []
        u.CountClipboardFormats.restype = ctypes.c_int
        u.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, w.DWORD, ctypes.c_size_t]
        u.keybd_event.restype = None
        k.GetCurrentThreadId.argtypes = []
        k.GetCurrentThreadId.restype = w.DWORD
        k.GlobalAlloc.argtypes = [w.UINT, ctypes.c_size_t]
        k.GlobalAlloc.restype = w.HGLOBAL
        k.GlobalFree.argtypes = [w.HGLOBAL]
        k.GlobalFree.restype = w.HGLOBAL
        k.GlobalLock.argtypes = [w.HGLOBAL]
        k.GlobalLock.restype = w.LPVOID
        k.GlobalUnlock.argtypes = [w.HGLOBAL]

    def _text(self, fn, hwnd, size=512):
        buf = ctypes.create_unicode_buffer(size)
        fn(hwnd, buf, size)
        return buf.value

    def _children(self, parent):
        found = []

        def collect(hwnd, _):
            found.append(hwnd)
            return True

        self.u.EnumChildWindows(parent, self.enum_proc(collect), 0)
        return found

    def _child(self, parent, cls):
        wanted = cls if isinstance(cls, tuple) else (cls,)
        kids = [h for h in self._children(parent) if self._text(self.u.GetClassNameW, h) in wanted]
        visible = [h for h in kids if self.u.IsWindowVisible(h)]
        if not visible:
            raise KakaoError("control_not_found", str(cls))
        return visible[0]

    def _visible_child(self, parent, cls, control_id):
        for hwnd in self._children(parent):
            if (
                self._text(self.u.GetClassNameW, hwnd) == cls
                and self.u.GetDlgCtrlID(hwnd) == control_id
                and self.u.IsWindowVisible(hwnd)
            ):
                return hwnd
        return None

    def main_window(self):
        return next(
            (h for t in MAIN_TITLES if (h := self.u.FindWindowW(CHAT_CLASS, t))), None
        )

    def chat_windows(self):
        """Map title to hwnds for open chat windows (the main window has no edit control)."""
        windows = {}

        def collect(hwnd, _):
            if self.u.IsWindowVisible(hwnd) and self._text(self.u.GetClassNameW, hwnd) == CHAT_CLASS:
                title = self._text(self.u.GetWindowTextW, hwnd)
                classes = {self._text(self.u.GetClassNameW, h) for h in self._children(hwnd)}
                if title and any(c in classes for c in EDIT_CLASSES) and LIST_CLASS in classes:
                    windows.setdefault(title, []).append(hwnd)
            return True

        self.u.EnumWindows(self.enum_proc(collect), 0)
        return windows

    def _send(self, hwnd, message, wparam, lparam, required=True):
        result = ctypes.c_size_t()
        if self.u.SendMessageTimeoutW(
            hwnd, message, wparam, lparam, 0, SEND_TIMEOUT_MS, ctypes.byref(result)
        ):
            return result.value
        if required:
            raise KakaoError("kakao_not_responding", "KakaoTalk did not answer; stopped")
        return None

    def _tap(self, key):
        self.u.keybd_event(key, 0, 0, 0)
        time.sleep(WAIT_TINY)
        self.u.keybd_event(key, 0, 2, 0)

    def _search_edit(self, main):
        """Reach the chat tab's search box. Ctrl+Tab changes tabs, Ctrl+F opens the box."""
        for _ in range(4):
            if self._visible_child(main, "EVA_Window", CHAT_PANEL_ID):
                break
            self.u.SetFocus(self._visible_child(main, LIST_CLASS, ROOM_LIST_ID) or main)
            self.u.keybd_event(self.VK_CONTROL, 0, 0, 0)
            try:
                self._tap(0x09)
            finally:
                self.u.keybd_event(self.VK_CONTROL, 0, 2, 0)
            time.sleep(WAIT_MEDIUM)
        panel = self._visible_child(main, "EVA_Window", CHAT_PANEL_ID)
        if not panel:
            raise KakaoError("chat_tab_unavailable")
        self.u.SetFocus(self._visible_child(panel, LIST_CLASS, ROOM_LIST_ID) or panel)
        for _ in range(3):
            edit = self._visible_child(panel, "Edit", SEARCH_EDIT_ID)
            if edit:
                return edit
            self.u.keybd_event(self.VK_CONTROL, 0, 0, 0)
            try:
                self._tap(ord("F"))
            finally:
                self.u.keybd_event(self.VK_CONTROL, 0, 2, 0)
            time.sleep(WAIT_LONG)
        raise KakaoError("search_unavailable")

    def _search(self, edit, text, required=True):
        buf = ctypes.create_unicode_buffer(text)
        self._send(edit, self.WM_SETTEXT, 0, ctypes.addressof(buf), required)
        en_change = (0x0300 << 16) | self.u.GetDlgCtrlID(edit)
        self._send(self.u.GetParent(edit), 0x0111, en_change, edit, required)

    def _double_click(self, hwnd, x, y):
        point = (y << 16) | x
        for message, wparam in ((0x0201, 1), (0x0202, 0), (0x0203, 1), (0x0202, 0)):
            self._send(hwnd, message, wparam, point)

    def open_room(self, title):
        """Search the chat list and open the room whose window title matches exactly.

        Opening a room marks its messages read. A row with another title is
        closed again and its title reported.
        """
        main = self.main_window()
        if not main:
            raise KakaoError("kakao_not_running")
        already = self.chat_windows().get(title)
        if already:
            return already[0]
        previous = self.u.GetForegroundWindow()
        me = self.k.GetCurrentThreadId()
        threads = {
            self.u.GetWindowThreadProcessId(h, None) for h in (main, previous) if h
        } - {me}
        for thread in threads:
            self.u.AttachThreadInput(me, thread, True)
        edit, others = None, []
        try:
            self.u.ShowWindow(main, 9 if self.u.IsIconic(main) else 5)
            self.u.SetForegroundWindow(main)
            time.sleep(WAIT_MEDIUM)
            if self.u.GetForegroundWindow() != main:
                raise KakaoError(
                    "focus_failed",
                    "could not bring KakaoTalk's main window forward; nothing opened",
                )
            edit = self._search_edit(main)
            plain = " ".join(re.sub(r"[^\w\s]", " ", title).split())
            queries = [title] + ([plain] if plain and plain != title else [])
            for query in queries:
                hwnd = self._open_from_search(main, edit, query, title, others)
                if hwnd:
                    return hwnd
            hint = (
                f"Opened and closed again: {others}"
                if others
                else "the search found nothing; is KakaoTalk logged in?"
            )
            raise KakaoError("room_not_found", f"no room with exactly this title. {hint}")
        finally:
            if edit:
                self._search(edit, "", required=False)
            if previous and previous != main:
                self.u.SetForegroundWindow(previous)
            for thread in threads:
                self.u.AttachThreadInput(me, thread, False)

    def _open_from_search(self, main, edit, query, title, others):
        self._search(edit, query)
        time.sleep(WAIT_WINDOW)
        rooms = self._visible_child(main, LIST_CLASS, ROOM_LIST_ID)
        if not rooms:
            raise KakaoError("search_unavailable")
        rect = w.RECT()
        self.u.GetClientRect(rooms, ctypes.byref(rect))
        for row in range(MAX_ROWS_TRIED):
            y = ROW_FIRST_Y + row * ROW_HEIGHT
            if y >= rect.bottom:
                break
            before = {h for hs in self.chat_windows().values() for h in hs}
            self._double_click(rooms, max(1, rect.right // 2), y)
            opened = []
            for _ in range(24):
                time.sleep(WAIT_SHORT)
                opened = [
                    (t, h)
                    for t, hs in self.chat_windows().items()
                    for h in hs
                    if h not in before
                ]
                if opened:
                    break
            if not opened:
                break
            for found, hwnd in opened:
                if found == title:
                    time.sleep(WAIT_WINDOW)
                    return hwnd
                others.append(found)
                self.u.PostMessageW(hwnd, 0x0010, 0, 0)
                time.sleep(WAIT_MEDIUM)
        return None

    def _post_ctrl(self, hwnd, key):
        """Press Ctrl+key on hwnd without taking focus."""
        target = self.u.GetWindowThreadProcessId(hwnd, None)
        me = self.k.GetCurrentThreadId()
        self.u.AttachThreadInput(me, target, True)
        try:
            state = (ctypes.c_ubyte * 256)()
            self.u.GetKeyboardState(state)
            saved = bytes(state)
            state[self.VK_CONTROL] |= 0x80
            self.u.SetKeyboardState(state)
            self.u.PostMessageW(hwnd, self.WM_KEYDOWN, key, 1)
            time.sleep(WAIT_SHORT)
            self.u.PostMessageW(hwnd, self.WM_KEYUP, key, 1 | 0xC0000000)
            time.sleep(WAIT_SHORT)
            self.u.SetKeyboardState((ctypes.c_ubyte * 256).from_buffer_copy(saved))
        finally:
            self.u.AttachThreadInput(me, target, False)

    def _open_clipboard(self):
        for _ in range(20):
            if self.u.OpenClipboard(None):
                return
            time.sleep(WAIT_SHORT)
        raise KakaoError("clipboard_busy")

    def _get_clip(self):
        self._open_clipboard()
        try:
            if not self.u.IsClipboardFormatAvailable(self.CF_UNICODETEXT):
                return None
            handle = self.u.GetClipboardData(self.CF_UNICODETEXT)
            pointer = self.k.GlobalLock(handle) if handle else None
            if not pointer:
                return None
            try:
                return ctypes.wstring_at(pointer)
            finally:
                self.k.GlobalUnlock(handle)
        finally:
            self.u.CloseClipboard()

    def _set_clip(self, text):
        self._open_clipboard()
        try:
            self.u.EmptyClipboard()
            if text is None:
                return
            data = text.encode("utf-16-le") + b"\0\0"
            handle = self.k.GlobalAlloc(0x0002, len(data))
            if not handle:
                raise KakaoError("clipboard_busy", "GlobalAlloc failed")
            ptr = self.k.GlobalLock(handle)
            if not ptr:
                self.k.GlobalFree(handle)
                raise KakaoError("clipboard_busy", "GlobalLock failed")
            try:
                ctypes.memmove(ptr, data, len(data))
            finally:
                self.k.GlobalUnlock(handle)
            if not self.u.SetClipboardData(self.CF_UNICODETEXT, handle):
                self.k.GlobalFree(handle)
                raise KakaoError("clipboard_busy", "SetClipboardData failed")
        finally:
            self.u.CloseClipboard()

    def read_raw(self, hwnd):
        """Copy the room's loaded messages via Ctrl+A/Ctrl+C; restore the clipboard."""
        if self.u.CountClipboardFormats() and not self.u.IsClipboardFormatAvailable(
            self.CF_UNICODETEXT
        ):
            raise KakaoError(
                "clipboard_has_non_text",
                "the clipboard holds an image or file; stopped so it is not lost",
            )
        previous = self._get_clip()
        self._set_clip(None)
        try:
            control = self._child(hwnd, LIST_CLASS)
            self._post_ctrl(control, ord("A"))
            self._post_ctrl(control, ord("C"))
            for _ in range(20):
                time.sleep(WAIT_SHORT)
                if copied := self._get_clip():
                    return copied
            raise KakaoError("empty_transcript", "the copy came back empty")
        finally:
            try:
                self._set_clip(previous)
            except KakaoError:
                pass


def handle(request):
    action = request.get("action", "")
    profile = request.get("profile") or {}
    if action == "send":
        return {
            "ok": False,
            "action": action,
            "profile": profile.get("name", "kakao"),
            "error": "kakao profile is read-only; sending is not implemented",
            "can_send": False,
        }
    win = Win32()
    main = win.main_window()
    rooms = profile.get("rooms") or []
    if action == "status":
        return {
            "ok": bool(main),
            "action": action,
            "profile": profile.get("name", "kakao"),
            "running": bool(main),
            "open_rooms": sorted(win.chat_windows()) if main else [],
            "rooms": rooms,
            "can_send": False,
            "read_only": True,
            "window_minimized": bool(main and win.u.IsIconic(main)),
            "login_screen": bool(main and not win.chat_windows() and win._search_edit(main) is None),
            "login_state": "login" if main and not win.chat_windows() and win._search_edit(main) is None else "none",
        }
    if not main:
        return {
            "ok": False,
            "action": action,
            "profile": profile.get("name", "kakao"),
            "error": "kakao_not_running",
        }
    if action == "inspect":
        limit = max(1, min(int(request.get("limit") or 60), 150))
        controls = []
        for hwnd in win._children(main)[:limit]:
            rect = w.RECT()
            win.u.GetWindowRect(hwnd, ctypes.byref(rect))
            controls.append(
                {
                    "class": win._text(win.u.GetClassNameW, hwnd),
                    "id": win.u.GetDlgCtrlID(hwnd),
                    "visible": bool(win.u.IsWindowVisible(hwnd)),
                    "rect": [rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top],
                }
            )
        return {
            "ok": True,
            "action": action,
            "profile": profile.get("name", "kakao"),
            "controls": controls,
        }
    if action == "read":
        room = str(request.get("room") or "").strip()
        if not room:
            return {
                "ok": True,
                "action": action,
                "profile": profile.get("name", "kakao"),
                "rooms": rooms,
                "open_rooms": sorted(win.chat_windows()),
                "messages": [],
            }
        title = resolve_room(profile, room)
        if not title:
            return {
                "ok": False,
                "action": action,
                "profile": profile.get("name", "kakao"),
                "error": f"room not in allowlist: {room}",
                "rooms": rooms,
            }
        count = max(1, min(int(request.get("count") or 10), 50))
        hwnd = win.open_room(title)
        messages = parse_messages(win.read_raw(hwnd))
        return {
            "ok": True,
            "action": action,
            "profile": profile.get("name", "kakao"),
            "room": title,
            "messages": format_messages(messages[-count:]),
        }
    return {"ok": False, "action": action, "error": f"unknown action: {action}"}


def main(argv):
    request = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    try:
        result = handle(request)
    except KakaoError as err:
        result = {
            "ok": False,
            "action": request.get("action", ""),
            "profile": (request.get("profile") or {}).get("name", "kakao"),
            "error": err.code,
            "detail": err.detail,
        }
    Path(request["result_file"]).write_text(
        json.dumps(result, ensure_ascii=False), encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
