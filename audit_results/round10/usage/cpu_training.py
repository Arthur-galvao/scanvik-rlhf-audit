import hashlib, json, math, os, platform, random, time, resource
from pathlib import Path
import numpy as np
import torch
from training.m1_bigram.tokenizer import CharTokenizer
from training.m1_transformer.config import GPTConfig
from training.m1_transformer.model import MiniGPT
from training.m1_transformer.train import train
from training.m1_transformer.generate import generate_text

SEED=20261226
BLOCK=64
STEPS=120
BATCH=8
root=Path(__file__).parent
dataset=Path("data/tinyshakespeare.txt")
raw=dataset.read_bytes()
text=raw.decode("utf-8")
a,b=int(.9*len(text)),int(.95*len(text))
texts=(text[:a],text[a:b],text[b:])
tokenizer=CharTokenizer(texts[0])
assert all(set(x)<=set(tokenizer.vocab) for x in texts)
data=tuple(torch.tensor(tokenizer.encode(x),dtype=torch.long) for x in texts)
assert tuple(len(x) for x in data)==tuple(map(len,texts))
assert all(tokenizer.decode(x.tolist())==txt for x,txt in zip(data,texts))
train_data,val_data,test_data=data
# Evaluate a fixed evenly distributed set of non-overlapping held-out windows.
starts=[i*BLOCK for i in range(0,(len(test_data)-1)//BLOCK,3)]
starts=starts[:256]
x=torch.stack([test_data[i:i+BLOCK] for i in starts])
y=torch.stack([test_data[i+1:i+BLOCK+1] for i in starts])

def seed():
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)

@torch.inference_mode()
def heldout(model):
    model.eval()
    total=0.
    correct=0
    n=0
    for i in range(0,len(x),8):
        a,b=x[i:i+8],y[i:i+8]
        logits,loss=model(a,b)
        total+=loss.item()*b.numel()
        correct+=(logits.argmax(-1)==b).sum().item()
        n+=b.numel()
    return dict(tokens=n,windows=len(starts),ce_nats=total/n,perplexity=math.exp(total/n),accuracy=correct/n)

config=GPTConfig(block_size=BLOCK,vocab_size=tokenizer.vocab_size,n_layer=4,n_head=4,d_model=128,dropout=.1)
torch.set_num_threads(max(1,(os.cpu_count() or 2)-1))
seed()
baseline=MiniGPT(config)
before=heldout(baseline)
del baseline
seed()
t0=time.perf_counter()
model=train(max_steps=STEPS,batch_size=BATCH,block_size=BLOCK,eval_interval=30,learning_rate=5e-4,save_checkpoint=True, custom_data=(train_data,val_data,tokenizer))
train_wall=time.perf_counter()-t0
after=heldout(model)
ckpt=Path("checkpoints/minigpt_shakespeare.pt")
assert ckpt.exists()
# Reload exactly the locally trained checkpoint through the public standalone utility.
prompt="JULIET:\n"
torch.manual_seed(SEED+1)
time0=time.perf_counter()
generated=generate_text(ckpt,prompt,200,temperature=.8,top_k=10)
reload_generate_seconds=time.perf_counter()-time0
assert generated.startswith(prompt) and len(generated)==len(prompt)+200
# Match actual learned-weights cache vs ordinary full-window path.
torch.set_num_threads(max(1,(os.cpu_count() or 2)-1))
model.eval()
p=torch.tensor([tokenizer.encode(prompt)],dtype=torch.long)
parity=[]
for n in [12,200]:
    for mode in ["greedy","seeded"]:
        temp=0. if mode=="greedy" else .8
        vals={}
        timings={}
        for cached in (True,False):
            times=[]
            for _ in range(3):
                torch.manual_seed(SEED+2)
                s=time.perf_counter()
                out=model.generate(p,n,temperature=temp,top_k=10,use_cache=cached)
                times.append(time.perf_counter()-s)
                vals[cached]=out
            timings[str(cached)]=times
        assert torch.equal(vals[True],vals[False])
        parity.append(dict(new_tokens=n,mode=mode,exact_equal=True,seconds=timings))
report=dict(source_tree="68fca0233542be3149358558df8df48bb2bd76ae",remote_main="383de2b8ce74ff7ea04b3dcaad87a2bf2cfa18c3",dataset_sha256=hashlib.sha256(raw).hexdigest(),dataset_bytes=len(raw),data_lengths=list(map(len,data)),vocab_size=tokenizer.vocab_size,seed=SEED,torch_version=torch.__version__,python=platform.python_version(),cpu_threads=torch.get_num_threads(),device=str(model.device),params=model.get_num_params(),steps=STEPS,batch=BATCH,block=BLOCK,train_tokens_seen=STEPS*BATCH*BLOCK,heldout_initial=before,heldout_trained=after,train_wall_seconds=train_wall,checkpoint_bytes=ckpt.stat().st_size,checkpoint_sha256=hashlib.sha256(ckpt.read_bytes()).hexdigest(),reload_generate_seconds=reload_generate_seconds,prompt_chars=len(prompt),generated_chars=len(generated),maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,model_generation_parity=parity)
(root/"results.json").write_text(json.dumps(report,indent=2)+"\n")
print("RESULT",json.dumps(report))
