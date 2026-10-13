"""M0 계약 존재 테스트 — 타입·필드만. 구현체 0건이어도 녹색 (DoD)."""

from minint.cards.spec import CardAction, CardField, CardSpec, L3Mode
from minint.media.kinds import Lifecycle, MediaKind
from minint.media.variant import FormatVariant
from minint.sites.protocol import SiteHandler


def test_site_handler_contract():
    for m in ("match", "classify", "download", "cookie_domains", "referer"):
        assert m in SiteHandler.__protocol_attrs__ or hasattr(SiteHandler, m)


def test_media_contract():
    assert {m.value for m in MediaKind} == {"video", "audio", "image", "gallery"}
    v = FormatVariant(kind=MediaKind.IMAGE, ext="jpg", label="full")
    assert (v.kind, v.ext, v.sort_keys) == (MediaKind.IMAGE, "jpg", ())
    assert {m.value for m in Lifecycle} >= {"live", "over", "upcoming"}


def test_card_contract():
    s = CardSpec(
        title="t",
        fields=(CardField(key="res", label="R"),),
        l3=L3Mode.INDETERMINATE,
        actions=(CardAction(id="save", label="저장"),),
    )
    assert (s.title, s.l3) == ("t", L3Mode.INDETERMINATE)
