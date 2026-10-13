"""log_buffer — 진행줄 버퍼·제자리 갱신 믹스인 (W-15).

ConciseLogConsole이 상속한다. self 버킷(_buffer·_progress_lines·te)과
렌더 단일 출처(_render_entry)·전체 치유(reflow)는 본체 소유 —
여기는 덕타이핑으로만 본다 (역import 금지).
"""
from __future__ import annotations

from collections import deque

from PySide6.QtGui import QTextCursor


class LogBufferMixin:

    def _surgical_replace(self, component_id: str, entry: dict,
                          old_msg: str | None) -> bool:
        """다중 블록 제자리 치환 — 피커 키press 경로용 (W-9, P-1b).

        피커 표는 버퍼 1엔트리→문서 K블록 연속 런이다 (verbatim 표식은
        K블록 전부에 귀속 ID를 든다). 끝 블록부터 K개를 한 줄씩 갈아낀다.
        줄 수 변경·빈줄 불일치·탐색 실패면 False (reflow 폴백).
        verbatim 표식은 손대지 않는다 — reflow 경로와 동일한 표식이라
        새로 어긋날 수 없다.
        """
        try:
            new_lines = str(entry.get("msg") or "").split("\n")
            old_k = str(old_msg or "").count("\n") + 1
            if len(new_lines) != old_k or not entry.get("no_wrap"):
                return False
            doc = self.te.document()
            blk = doc.lastBlock()
            last = None
            for _ in range(self._SURGICAL_SCAN_CAP):
                if not blk.isValid():
                    break
                if getattr(blk.userData(), "component_id", None) == component_id:
                    last = blk
                    break
                blk = blk.previous()
            if last is None:
                return False
            # 런 시작 — 끝에서 K-1칸 뒤. 경계(이전 블록 타 ID) 확인.
            first = last
            for _ in range(old_k - 1):
                _p = first.previous()
                if not _p.isValid():
                    return False
                first = _p
            _prev = first.previous()
            if (_prev.isValid() and getattr(
                    _prev.userData(), "component_id", None) == component_id):
                return False
            before = doc.blockCount()
            _ls = entry.get("line_spans")
            cursor = QTextCursor(doc)
            cursor.beginEditBlock()
            try:
                _b = first
                for _i, _line in enumerate(new_lines):
                    if not _b.isValid():
                        return False
                    _pos, _len = _b.position(), _b.length()
                    if _line == "" and _len < 2:
                        _b = _b.next()
                        continue
                    if _len < 2:
                        return False
                    cursor.setPosition(_pos)
                    cursor.setPosition(
                        _pos + _len - 1, QTextCursor.MoveMode.KeepAnchor)
                    cursor.removeSelectedText()
                    cursor.setPosition(_pos)
                    _sub = dict(entry)
                    _sub["msg"] = _line
                    # [W-9] userData 보존 — _render_entry가 첫 줄에 표식을
                    # 덧씌우면 verbatim run이 깨져 오버레이가 표를 잃는다.
                    _sub["media_ref"] = None
                    _sub["component_id"] = None
                    _sub["line_spans"] = (
                        _ls[_i:_i + 1] if isinstance(_ls, list)
                        and _i < len(_ls) else None)
                    if self._render_entry(cursor, _sub, mark=False) != 1:
                        return False
                    _b = _b.next()
            finally:
                cursor.endEditBlock()
            if doc.blockCount() != before:
                self.reflow()  # tripwire — 어긋나면 전체로 치유
            return True
        except Exception:  # noqa: BLE001 — surgical 실패는 reflow가 받는다
            return False

    def _buffer_retain(self, keep) -> None:
        """조건 유지 필터 — deque 상한을 보존한다.

        리스트로 바꿔치면 maxlen이 사라져 버퍼·문서가 무한히 자란다.
        틱이 계속 붙는 장시간 세션에서 reflow·재주사가 무거워져
        버벅임→프리징으로 간다 (버퍼·틱 충돌).
        """
        buf = self._buffer
        if isinstance(buf, deque):
            self._buffer = deque(
                (e for e in buf if keep(e)), maxlen=buf.maxlen or 4096)
        else:
            self._buffer = [e for e in buf if keep(e)]

    def finalize_lines(self, items) -> int:
        """진행줄 일괄 마감 — 버퍼 제자리 확정 후 reflow 1회 (P-1).

        카드 마감 4줄이 append 4연발로 reflow 4회(약 1.4s/건)를 내던
        폭풍을 1회로 줄인다. items는 (component_id, msg, spans,
        is_error) 목록. 미시드분은 건너뛴다. 확정한 줄 수를 돌려준다.
        """
        done = 0
        for cid, msg, spans, is_error in items:
            idx = self._progress_lines.pop(cid, None)
            if idx is None or not (0 <= idx < len(self._buffer)):
                continue
            e = self._buffer[idx]
            if e.get("component_id") != cid:
                continue
            e["msg"] = str(msg)
            e["is_progress"] = False
            e["is_status"] = False
            e["is_error"] = bool(is_error)
            e["spans"] = list(spans) if spans is not None else None
            done += 1
        if done:
            self.reflow()
        return done

    def remove_components(self, ids) -> int:
        """진행줄 일괄 제거 — retain·인덱스·reflow 각 1회 (P-1).

        카드 삭제 4줄이 remove 4연발로 reflow 4회를 내던 폭풍을
        1회로 줄인다. 지운 줄 수를 돌려준다.
        """
        want = set(ids or [])
        if not want:
            return 0
        before = len(self._buffer)
        self._buffer_retain(lambda e: e.get("component_id") not in want)
        removed = before - len(self._buffer)
        if not removed:
            return 0
        for cid in want:
            self._progress_lines.pop(cid, None)
        self._rebuild_progress_index()
        self.reflow()
        return removed

    def remove_component(self, component_id: str) -> bool:
        """component_id 엔트리 제거 (버퍼+화면) — 다음 표시는 끝에서 새로 난다.

        [위치 고정 버그] remove가 빈 문자열 치환이면 husk 엔트리가 옛 자리에
        남아, 다음 pick 표가 이전 작업 분석줄 다음에 튀어나온다.
        clear_component(진행 슬롯 전용)와 달리 추적 여부와 무관하게 제거한다.
        """
        if not component_id:
            return False
        before = len(self._buffer)
        self._buffer_retain(lambda e: e.get("component_id") != component_id)
        if len(self._buffer) == before:
            return False
        self._progress_lines.pop(component_id, None)
        self._rebuild_progress_index()
        self.reflow()
        return True

    def clear_component(self, component_id: str) -> bool:
        """추적 중인 진행 슬롯을 화면·버퍼에서 제거한다.

        [사용자 결정] 설치가 끝나면 슬롯은 사라진다 — 성공 마감 줄을
        남기지 않는다. 실패는 남긴다(증거, finalize 경로). F12·파일에는
        전량 남으므로 잃는 정보가 없다. 추적 중이 아니면 False를 돌려
        호출부가 기존 경로(append/finalize)로 폴백한다.
        """
        if not component_id or component_id not in self._progress_lines:
            return False
        self._progress_lines.pop(component_id, None)
        self._buffer_retain(lambda e: e.get("component_id") != component_id)
        self._rebuild_progress_index()
        self.reflow()
        return True

    def _buffer_push(self, entry: dict) -> None:
        """버퍼 추가 + deque 추방 시 진행줄 인덱스 동반 이동 (S1).

        maxlen 상한(4096)에 걸리면 왼쪽이 떨어지며 저장 인덱스가 전부
        어긋난다 — 틱이 엉뚱한 항목을 덮쓰기 전에 여기서 같이 당긴다.
        """
        buf = self._buffer
        if isinstance(buf, deque) and buf.maxlen and len(buf) >= buf.maxlen:
            self._progress_lines = {
                k: i - 1 for k, i in self._progress_lines.items() if i - 1 >= 0}
        buf.append(entry)

    def _rebuild_progress_index(self) -> None:
        """버퍼 필터링 후 진행줄 인덱스 재구성 (S1).

        중간 항목 제거(close/remove)는 뒤쪽 인덱스를 전부 어긋나게 한다.
        꼬리 pop만 하는 drop_trailing과 달리 여기는 전수 재주사가 필수다.
        """
        self._progress_lines = {
            e.get("component_id"): i
            for i, e in enumerate(self._buffer)
            if e.get("component_id") and e.get("is_progress")}

    def _update_progress_line(
        self, component_id: str, msg: str, is_error: bool, fg_color: str,
        no_wrap: bool, media_ref: str | None = None,
        spans: list | None = None, verdict: dict | str | None = None,
    ):
        """특정 컴포넌트의 진행률 라인을 갱신 (버퍼 교체 + surgical).

        [S1] 틱은 문서 1블록만 고친다 — 전체 reflow(O(N))는 폴백.
        렌더 함수는 reflow와 공유(`_render_entry`)하므로 두 경로가
        어긋날 수 없다 (BUG-22류 이중 기록 원천 차단).
        """
        idx = self._progress_lines.get(component_id)
        if idx is None or not (0 <= idx < len(self._buffer)) or (
                self._buffer[idx].get("component_id") != component_id):
            # 어긋난 인덱스는 재주사로 치유 (추방·필터 경합 대비).
            self._rebuild_progress_index()
            idx = self._progress_lines.get(component_id)
        if idx is None:
            # [재입양] 인덱스에 없는데 살아있는(`is_progress`) 예전 엔트리를
            # 살린다 — 같은 component로 새 엔트리를 쌓으면 reflow가 둘 다
            # 그려 복제 카드가 된다 (스냅샷 연속 누적 실측). 가장 마지막
            # 생존분을 깨운다. detach/finalize로 굳은(`is_progress=False`)
            # 엔트리는 살리지 않는다 — 새 틱은 반드시 새 줄이다.
            for _i in range(len(self._buffer) - 1, -1, -1):
                if self._buffer[_i].get("component_id") == component_id \
                        and self._buffer[_i].get("is_progress"):
                    idx = _i
                    break
        entry = {
            "msg": msg,
            "is_status": False,
            "is_error": is_error,
            "fg_color": fg_color,
            "no_wrap": bool(no_wrap),
            "component_id": component_id,
            "is_progress": True,
            "media_ref": media_ref,
            "spans": spans,
            "verdict": verdict,
        }
        if idx is not None and 0 <= idx < len(self._buffer) and (
                self._buffer[idx].get("component_id") == component_id):
            # 기존 버퍼 엔트리 갱신 (재입양 포함 — 잠금이 풀린다)
            self._buffer[idx] = entry
            self._progress_lines[component_id] = idx
        else:
            # 새 진행 라인 추가
            self._buffer_push(entry)
            self._progress_lines[component_id] = len(self._buffer) - 1

        if not self._surgical_progress(component_id, entry):
            self.reflow()

    # 뒤쪽부터 뒤진다 — 진행줄은 보통 꼬리에 산다. 못 찾으면 reflow 폴백.
    # 상한은 버퍼 maxlen(4096)과 쌍을 이룬다: 매립 카드도 스캔으로 잡고
    # reflow 폭풍을 막는다. 스캔 1건은 getattr 수준이라 상한을 채워도 수 ms.
    # (실측: 3000줄 문서 매립 틱 2596ms → 12ms)
    _SURGICAL_SCAN_CAP = 4096

    def _surgical_progress(self, component_id: str, entry: dict) -> bool:
        """진행줄 1블록 제자리 재렌더 — 성공 True, 아니면 False(reflow 요)."""
        try:
            msg = str(entry.get("msg") or "")
            # 단일 블록 보증: 개행 없음 + wrap 없음(no_wrap→1줄, 실측 아님 구조).
            if "\n" in msg or not entry.get("no_wrap"):
                return False
            doc = self.te.document()
            blk = doc.lastBlock()
            found = None
            for _ in range(self._SURGICAL_SCAN_CAP):
                if not blk.isValid():
                    break
                if getattr(blk.userData(), "component_id", None) == component_id:
                    found = blk
                    break
                blk = blk.previous()
            if found is None:
                return False
            before = doc.blockCount()
            pos, length = found.position(), found.length()
            if length < 2:
                return False
            cursor = QTextCursor(doc)  # 가시 커서 untouched (선택 보존)
            cursor.beginEditBlock()
            try:
                cursor.setPosition(pos)
                cursor.setPosition(pos + length - 1, QTextCursor.MoveMode.KeepAnchor)
                cursor.removeSelectedText()
                cursor.setPosition(pos)
                if self._render_entry(cursor, entry) != 1:
                    return False
            finally:
                cursor.endEditBlock()
            if doc.blockCount() != before:
                self.reflow()  # tripwire — 어긋나면 전체로 치유
            return True
        except Exception:  # noqa: BLE001 — surgical 실패는 reflow가 받는다
            return False
