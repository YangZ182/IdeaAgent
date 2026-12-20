"""Extract up to 30 seconds/person/part using AMI manual time annotations.

This bypasses diarization and calls the same loaded speaker-embedding model.
The vectors are annotation-assisted controls, not production cluster centroids.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import importlib.metadata
import json
import logging
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import threading
import time
from typing import Any
from xml.etree import ElementTree
import zipfile

from extract_all import ROOT, FFMPEG_DIR, MODEL, digest, save, stamp


OUTPUT = Path(__file__).resolve().parent / "artifacts" / "all-current-annotated-20261127"
RATE = 16000
SEED = 20261127


def merge(intervals):
    result = []
    for start, end in sorted(intervals):
        if end <= start:
            continue
        if result and start <= result[-1][1]:
            result[-1][1] = max(result[-1][1], end)
        else:
            result.append([start, end])
    return result


def subtract(intervals, excluded):
    result = []
    excluded = merge(excluded)
    for start, end in intervals:
        cursor = start
        for left, right in excluded:
            if right <= cursor:
                continue
            if left >= end:
                break
            if left > cursor:
                result.append([cursor, min(left, end)])
            cursor = max(cursor, right)
            if cursor >= end:
                break
        if cursor < end:
            result.append([cursor, end])
    return result


def clip(intervals, start, end):
    return merge([[max(start, left), min(end, right)] for left, right in intervals if right > start and left < end])


def first_samples(intervals, sample_count):
    result = []
    for start, end in intervals:
        if sample_count <= 0:
            break
        end = min(end, start + sample_count)
        result.append([start, end])
        sample_count -= end - start
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--limit", type=int, default=0, help="Process this many source recordings for a bounded timing trial.")
    args = parser.parse_args()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "extractions").mkdir(exist_ok=True)
    if (OUTPUT / "manifest.json").exists() and not args.resume:
        raise SystemExit("Existing outputs: inspect them and explicitly pass --resume.")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.FileHandler(OUTPUT / "extract.log", encoding="utf-8"), logging.StreamHandler()])
    logger = logging.getLogger("annotation-embedding")
    os.environ["PATH"] = str(FFMPEG_DIR) + os.pathsep + os.environ.get("PATH", "")
    os.environ.setdefault("HF_HOME", str(ROOT / ".idea-agent" / "hf-cache"))
    os.environ.setdefault("TORCH_HOME", str(ROOT / ".idea-agent" / "torch-cache"))
    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    os.environ["PYANNOTE_METRICS_ENABLED"] = "0"
    if os.name == "nt":
        dll_directory = os.add_dll_directory(str(FFMPEG_DIR))
    from dotenv import dotenv_values
    import numpy as np
    import torch
    from omegaconf import ListConfig
    from omegaconf.base import ContainerMetadata, Metadata
    from omegaconf.nodes import AnyNode
    from pyannote.audio.core.model import Introspection
    from pyannote.audio.core.task import Problem, Resolution, Specifications
    from torch.torch_version import TorchVersion
    from whisperx.diarize import DiarizationPipeline

    torch.set_num_threads(4)
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    allowlist = [ListConfig, ContainerMetadata, Metadata, AnyNode, Introspection,
                 Problem, Resolution, Specifications, TorchVersion, Any, defaultdict, list, int, dict]
    sources = sorted((ROOT / "data" / "datasets").glob("AMI *.m4a"))
    sources += [ROOT / ".idea-agent" / "speaker-qa" / f"{code}.wav" for code in ("ES2003b", "ES2003c")]
    annotation_path = ROOT / ".idea-agent" / "speaker-qa" / "annotations.zip"
    archive = zipfile.ZipFile(annotation_path)
    meetings = ElementTree.fromstring(archive.read("corpusResources/meetings.xml"))
    identities = {meeting.get("observation"): {speaker.get("nxt_agent"): speaker.get("global_name")
                  for speaker in meeting if speaker.tag == "speaker"} for meeting in meetings}
    versions = {name: importlib.metadata.version(name) for name in ("torch", "whisperx", "pyannote.audio")}
    manifest = {"started_at": stamp(), "pid": os.getpid(), "python": sys.executable, "versions": versions,
                "method": "AMI manual utterance intervals minus other-speaker overlaps; first 30 clean seconds/person/part; non-overlapping 10-second blocks; duration-weighted raw mean then L2 normalization",
                "ground_truth_assistance": True, "diarization_executed": False, "model": MODEL,
                "torch_threads": 4, "embedding_batch_size": 8, "random_seed": SEED,
                "script_sha256": digest(Path(__file__)), "helper_sha256": digest(Path(__file__).with_name("extract_all.py")),
                "annotations_sha256": digest(annotation_path), "input_sources": [
                    {"recording_code": p.stem.removeprefix("AMI "), "source_path": str(p), "source_sha256": digest(p)}
                    for p in sources], "inputs": [], "failures": []}
    prior = json.loads((OUTPUT / "manifest.json").read_text(encoding="utf-8")) if args.resume else None
    if prior:
        if prior["input_sources"] != manifest["input_sources"]:
            raise RuntimeError("Input source manifest changed; do not resume.")
        manifest["original_started_at"] = prior.get("original_started_at", prior["started_at"])
    state = {"pid": os.getpid(), "status": "loading_model", "total_recordings": len(sources),
             "completed_recordings": 0, "completed_parts": 0, "failures": []}

    def progress(**fields):
        state.update(fields, updated_at=stamp())
        save(OUTPUT / "extraction-progress.json", state)

    progress()
    save(OUTPUT / "manifest.json", manifest)
    loaded = time.monotonic()
    with torch.serialization.safe_globals(allowlist):
        pipeline = DiarizationPipeline(model_name=MODEL, device="cpu", token=os.environ.get("HF_TOKEN") or
                                       dotenv_values(ROOT / ".env", interpolate=False).get("HF_TOKEN"))
    embedding = pipeline.model._embedding
    if embedding.sample_rate != RATE:
        raise RuntimeError("Embedding sample rate differs from frozen 16 kHz preprocessing.")
    manifest["embedding_class"] = f"{type(embedding).__module__}.{type(embedding).__name__}"
    manifest["embedding_dimension"] = embedding.dimension
    ref = ROOT / ".idea-agent" / "hf-cache" / "hub" / "models--pyannote--speaker-diarization-community-1" / "refs" / "main"
    manifest["model_snapshot"] = ref.read_text().strip() if ref.exists() else None
    logger.info("Embedding model loaded in %.2fs; %s, dimension=%s", time.monotonic()-loaded, type(embedding).__name__, embedding.dimension)
    batch_started = time.monotonic()
    for index, source in enumerate(sources[:args.limit] if args.limit else sources):
        code = source.stem.removeprefix("AMI ")
        progress(status="decoding", recording_code=code, recording_index=index+1)
        recording_started = time.monotonic()
        decoded = subprocess.run([str(FFMPEG_DIR / "ffmpeg.exe"), "-nostdin", "-v", "error", "-i", str(source),
                                  "-f", "f32le", "-ac", "1", "-ar", str(RATE), "pipe:1"], capture_output=True,
                                 check=True, timeout=300)
        audio = np.frombuffer(decoded.stdout, dtype="<f4").copy()
        pcm_hash = __import__("hashlib").sha256(audio.tobytes()).hexdigest()
        source_hash = manifest["input_sources"][index]["source_sha256"]
        midpoint = len(audio)//2
        parts = {"full": (0,len(audio)), "enroll": (0,max(0,midpoint-5*RATE)),
                 "probe": (min(len(audio),midpoint+5*RATE),len(audio))}
        utterances = {}
        for agent in identities[code]:
            elements = ElementTree.fromstring(archive.read(f"segments/{code}.{agent}.segments.xml"))
            utterances[agent] = merge([[round(float(e.get("transcriber_start"))*RATE),
                                        round(float(e.get("transcriber_end"))*RATE)] for e in elements
                                       if e.get("transcriber_start") is not None and e.get("transcriber_end") is not None])
        entry = {"recording_code":code,"duration_seconds":len(audio)/RATE,"source_path":str(source),
                 "source_sha256":source_hash,"pcm_sha256":pcm_hash,"parts":{}}
        for part,(left,right) in parts.items():
            target = OUTPUT / "extractions" / code / f"{part}.json"
            target.parent.mkdir(exist_ok=True)
            if args.resume and target.exists():
                saved=json.loads(target.read_text(encoding="utf-8"))
                if saved["source_sha256"]!=source_hash or not saved.get("ground_truth_assistance"):
                    raise RuntimeError("Output provenance mismatch; refusing reuse.")
                entry["parts"][part]={"status":"reused","path":str(target),"elapsed_seconds":saved["elapsed_seconds"]}
                state["completed_parts"]+=1
                continue
            progress(status="extracting",part=part,phase_started_at=stamp(),completed_blocks=0)
            started=time.monotonic()
            metadata,segments,blocks,owners,lengths={},{},[],[],[]
            for agent,person in sorted(identities[code].items()):
                own=clip(utterances[agent],left,right)
                others=merge([span for other,values in utterances.items() if other!=agent for span in clip(values,left,right)])
                clean=subtract(own,others)
                available=sum(b-a for a,b in clean)
                chosen=first_samples(clean,30*RATE)
                selected=sum(b-a for a,b in chosen)
                remainder=selected%(10*RATE)
                discarded=remainder if remainder<3*RATE else 0
                used=selected-discarded
                chosen=first_samples(chosen,used)
                meta={"global_id":person,"annotated_seconds":sum(b-a for a,b in own)/RATE,
                      "clean_available_seconds":available/RATE,"overlap_removed_seconds":(sum(b-a for a,b in own)-available)/RATE,
                      "sampled_seconds":used/RATE,"sampled_intervals_absolute":[[a/RATE,b/RATE] for a,b in chosen],
                      "discarded_short_tail_seconds":discarded/RATE,"block_count":0,"tail_padding_seconds":0,
                      "invalid_reason":None}
                metadata[agent]=meta
                segments[agent]=[{"start":(a-left)/RATE,"end":(b-left)/RATE,"speaker":agent} for a,b in chosen]
                if used<3*RATE:
                    meta["invalid_reason"]="less_than_three_clean_seconds"
                    continue
                voice=np.concatenate([audio[a:b] for a,b in chosen])
                for start in range(0,len(voice),10*RATE):
                    block=voice[start:start+10*RATE]
                    if len(block)<3*RATE:
                        continue
                    lengths.append(len(block)/RATE)
                    owners.append(agent)
                    blocks.append(np.pad(block,(0,10*RATE-len(block))))
                    meta["block_count"]+=1
                    meta["tail_padding_seconds"]+=(10*RATE-len(block))/RATE
            logger.info("START %s %s: %d blocks, %d people",code,part,len(blocks),len(metadata))
            vectors=defaultdict(list)
            weights=defaultdict(list)
            def timed_out():
                logger.error("HARD TIMEOUT %s %s",code,part)
                progress(status="timeout",recording_code=code,part=part)
                os._exit(124)
            timer=threading.Timer(3600,timed_out)
            timer.daemon=True
            timer.start()
            try:
                random.seed(SEED);np.random.seed(SEED);torch.manual_seed(SEED)
                for batch in range(0,len(blocks),8):
                    waveforms=torch.from_numpy(np.stack(blocks[batch:batch+8])[:,None,:])
                    with torch.inference_mode(),torch.serialization.safe_globals(allowlist):
                        values=embedding(waveforms)
                    for position,vector in enumerate(values):
                        owner=owners[batch+position]
                        if np.isfinite(vector).all() and np.linalg.norm(vector)>0:
                            vectors[owner].append(vector.astype(np.float64))
                            weights[owner].append(lengths[batch+position])
                        else:
                            metadata[owner].setdefault("invalid_blocks",0)
                            metadata[owner]["invalid_blocks"]+=1
                    progress(completed_blocks=min(batch+8,len(blocks)),total_blocks=len(blocks),phase_elapsed_seconds=time.monotonic()-started)
                embeddings={}
                for agent in metadata:
                    if not vectors[agent]:
                        embeddings[agent]=None
                        metadata[agent]["invalid_reason"]=metadata[agent]["invalid_reason"] or "all_blocks_invalid"
                        continue
                    vector=np.average(np.stack(vectors[agent]),axis=0,weights=weights[agent])
                    norm=np.linalg.norm(vector)
                    embeddings[agent]=(vector/norm).tolist() if math.isfinite(norm) and norm>0 else None
                    metadata[agent]["valid_block_seconds"]=sum(weights[agent])
                    if embeddings[agent] is None:metadata[agent]["invalid_reason"]="invalid_pooled_vector"
                output={"recording_code":code,"source_path":str(source),"source_sha256":source_hash,"pcm_sha256":pcm_hash,
                        "part_pcm_sha256":__import__("hashlib").sha256(audio[left:right].tobytes()).hexdigest(),
                        "part":part,"offset_seconds":left/RATE,"duration_seconds":(right-left)/RATE,"sample_rate":RATE,
                        "model":MODEL,"model_snapshot":manifest["model_snapshot"],"versions":versions,
                        "random_seed":SEED,"torch_threads":4,"embedding_batch_size":8,"ground_truth_assistance":True,
                        "method":manifest["method"],"segments":[segment for rows in segments.values() for segment in rows],
                        "speaker_embeddings":embeddings,"oracle_speaker_metadata":metadata,
                        "elapsed_seconds":time.monotonic()-started,"completed_at":stamp()}
                save(target,output)
                entry["parts"][part]={"status":"completed","path":str(target),"elapsed_seconds":output["elapsed_seconds"],
                                      "speakers":len(embeddings),"valid_speakers":sum(v is not None for v in embeddings.values())}
                state["completed_parts"]+=1
                logger.info("DONE %s %s in %.2fs, %d/%d valid vectors",code,part,output["elapsed_seconds"],
                            entry["parts"][part]["valid_speakers"],len(embeddings))
            except Exception as error:
                detail={"recording_code":code,"part":part,"type":type(error).__name__,"message":str(error)}
                logger.exception("FAILED %s %s",code,part)
                manifest["failures"].append(detail);state["failures"].append(detail)
                entry["parts"][part]={"status":"failed","error":detail}
            finally:
                timer.cancel()
            save(OUTPUT/"manifest.json",{**manifest,"inputs":[*manifest["inputs"],entry]})
        entry["elapsed_seconds"]=time.monotonic()-recording_started
        manifest["inputs"].append(entry)
        state["completed_recordings"]+=1
        progress(batch_elapsed_seconds=time.monotonic()-batch_started)
        save(OUTPUT/"manifest.json",manifest)
        logger.info("RECORD DONE %s %.2fs",code,entry["elapsed_seconds"])
    manifest["completed_at"]=stamp()
    manifest["batch_elapsed_seconds"]=time.monotonic()-batch_started
    save(OUTPUT/"manifest.json",manifest)
    progress(status="completed_with_failures" if state["failures"] else "partial_completed" if args.limit else "completed")
    logger.info("BATCH DONE: %d recordings, %d parts, %d failures",state["completed_recordings"],state["completed_parts"],len(state["failures"]))


if __name__ == "__main__":
    main()
