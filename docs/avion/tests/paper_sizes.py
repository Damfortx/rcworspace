"""Desde la raíz, ejecutar con .venv/bin/python docs/avion/tests/paper_sizes.py."""
from pathlib import Path
import json
import re
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
from mech3d import foamboard as fb

for page in ('Letter', 'A4', 'Oficio', 'Legal', 'Pliego', 'Full'):
    design = {'foam': {'page': page}}
    pl = json.loads(fb.plans_json(design))
    layout = pl['print_layout']
    assert pl['foam']['page'] == page
    data = fb.pdf_from_plans(pl, page)
    boxes = re.findall(rb'/MediaBox\s*\[0 0 ([\d.]+) ([\d.]+)\]', data)
    assert len(boxes) > layout['pages']
    for x, y in boxes:
        assert abs(float(x)/fb.PT - layout['w']) < .01
        assert abs(float(y)/fb.PT - layout['h']) < .01
    if page == 'Full':
        assert all(pair == [1,1] for pair in layout['tiles'])
        assert layout['ov'] == 0
    print(page, layout['pages'])
