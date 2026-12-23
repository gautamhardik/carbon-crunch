from conftest import FakeEngine, image_bytes, lines

from receipt_reader.pipeline import ReceiptPipeline


def layout_of(tokens, turns=0):
    engine = FakeEngine(tokens)
    engine.turns = turns
    return ReceiptPipeline(engine=engine).process_bytes("r", image_bytes((200, 300)), layout=True).layout


def test_positions_are_left_out_unless_asked_for(good_receipt):
    assert ReceiptPipeline(engine=FakeEngine(good_receipt)).process_bytes("r", image_bytes()).layout is None


def test_each_value_points_at_its_line(good_receipt):
    layout = layout_of(good_receipt)
    marks = {m.role: m for m in layout.marks}
    assert marks["total"].value == "15.00"
    assert marks["total"].box[0] == (50, 100 + 6 * 40)  # the seventh line
    assert marks["store"].value == "BOOK TALK SDN BHD"
    assert [m.value for m in layout.marks if m.role == "item"] == ["9.00", "6.00"]
    assert len(layout.words) == len(good_receipt)


def test_proofs_name_the_lines_they_rest_on(good_receipt):
    layout = layout_of(good_receipt)
    by_id = {m.id: m.role for m in layout.marks}
    proof = next(p for p in layout.proofs if p.text.startswith("payment"))
    assert proof.agrees
    assert {by_id[i] for i in proof.marks} == {"payment", "change"}


def test_conflicts_are_traced_too():
    layout = layout_of(lines("ACME SDN BHD", "PEN|4.00", "BOOK|6.00", "Total|10.00", "VISA|12.00"))
    conflict = next(p for p in layout.proofs if not p.agrees)
    assert [layout.marks[i].value for i in conflict.marks] == ["12.00"]


def test_a_turned_page_reports_its_size_as_read(good_receipt):
    layout = layout_of(good_receipt, turns=1)
    assert (layout.width, layout.height, layout.quarter_turns) == (300, 200, 1)
