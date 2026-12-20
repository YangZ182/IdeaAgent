"""Local multilingual E5 encoding with utterance-aware chunks and content caches."""
import hashlib
import json
import numpy as np
import torch
from transformers import AutoModel, AutoTokenizer
from inventory import ROOT

MODEL_DIR = ROOT / 'artifacts/runs/rq3/cache/multilingual-e5-base'
CACHE = ROOT / 'artifacts/runs/rq3/cache/embeddings'


class Encoder:
    def __init__(self):
        self.tokenizer = AutoTokenizer.from_pretrained(MODEL_DIR, local_files_only=True)
        self.model = AutoModel.from_pretrained(MODEL_DIR, local_files_only=True).eval()
        self.device = 'cuda' if torch.cuda.is_available() else 'cpu'
        self.model.to(self.device)
        fingerprints = {}
        for name in ['config.json', 'model.safetensors', 'tokenizer.json']:
            digest = hashlib.sha256()
            with (MODEL_DIR/name).open('rb') as stream:
                for part in iter(lambda:stream.read(1024*1024), b''):
                    digest.update(part)
            fingerprints[name] = digest.hexdigest()
        self.identity = dict(model='intfloat/multilingual-e5-base', fingerprints=fingerprints,
                             pooling='masked_mean_then_equal_chunk_mean_then_l2', max_length=512)

    def split(self, utterances, prefix):
        chunks, current = [], ''
        for utterance in utterances:
            tokens = self.tokenizer.encode(utterance, add_special_tokens=False)
            # Reserve space for prefix and special tokens. Oversized utterances
            # are split without dropping their trailing tokens.
            pieces = [self.tokenizer.decode(tokens[i:i+480], skip_special_tokens=True)
                      for i in range(0,len(tokens),480)]
            for piece in pieces:
                candidate = (current+'\n'+piece).strip()
                if len(self.tokenizer.encode(prefix+candidate)) > 512:
                    if current:
                        chunks.append(prefix+current)
                    current = piece
                else:
                    current = candidate
        if current:
            chunks.append(prefix+current)
        if not chunks:
            chunks = [prefix]
        assert all(len(self.tokenizer.encode(c)) <= 512 for c in chunks)
        return chunks

    def encode(self, utterances, kind):
        assert kind in {'query','passage'}
        payload = dict(identity=self.identity, kind=kind, utterances=utterances)
        key = hashlib.sha256(json.dumps(payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        CACHE.mkdir(parents=True,exist_ok=True)
        path = CACHE/(key+'.npy')
        if path.exists():
            return np.load(path,allow_pickle=False)
        chunks = self.split(utterances,kind+': ')
        vectors=[]
        with torch.inference_mode():
            for start in range(0,len(chunks),8):
                batch = self.tokenizer(chunks[start:start+8],padding=True,return_tensors='pt').to(self.device)
                hidden = self.model(**batch).last_hidden_state
                mask = batch['attention_mask'].unsqueeze(-1).bool()
                pooled = hidden.masked_fill(~mask,0).sum(1)/mask.sum(1)
                vectors.extend(pooled.cpu().numpy())
        value=np.mean(vectors,axis=0)
        value=value/np.linalg.norm(value)
        assert np.isfinite(value).all() and np.isclose(np.linalg.norm(value),1)
        np.save(path,value,allow_pickle=False)
        (CACHE/(key+'.json')).write_text(json.dumps(dict(**payload,chunks=chunks),ensure_ascii=False,indent=2),encoding='utf-8')
        return value
