import importlib.util
import sys

sys.path.insert(0, "src")
spec = importlib.util.spec_from_file_location(
    "qbd", r"experiments\question_breakdown\run_question_breakdown.py"
)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

for meeting in ["ES2004a", "TS3010a", "IS1004a"]:
    words = m.load_ami_words(meeting)
    chunks = m.words_to_chunks(words)
    print(f"=== {meeting}: words={len(words)} chunks={len(chunks)}")
    for c in chunks[:2]:
        print(f"  [{c['speaker']}] {c['start_timestamp']:.1f}-{c['end_timestamp']:.1f}: {c['content'][:100]}")
