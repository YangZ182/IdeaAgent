from pypdf import PdfReader
from pathlib import Path
import re

papers = ["ProActor", "FAMER", "ProactiveEval", "SAGE-Agent", "AskBeforePlan", "InfoGather", "ATRBench"]
out = Path("intros")
out.mkdir(exist_ok=True)

for name in papers:
    pdf = Path("papers") / f"{name}.pdf"
    try:
        r = PdfReader(str(pdf))
        # extract first 3 pages (intro is on pages 1-2 usually)
        text = "\n".join((p.extract_text() or "") for p in r.pages[:3])
        text = re.sub(r"\n{3,}", "\n\n", text)
        (out / f"{name}.txt").write_text(text, encoding="utf-8")
        print(f"{name}: {len(r.pages)} pages, intro chars={len(text)}")
    except Exception as e:
        print(f"{name}: ERROR {e}")
