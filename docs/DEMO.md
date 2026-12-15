# Restarting the project for a demo

## 1. Start (one command)

```
cd ~/Desktop/my-projects/FYP_LEGAL_CASE
scripts/demo.sh --hub
```

Wait for `chat: ready`, `embedding: ready`, then open **http://127.0.0.1:8501**.
The first start takes about a minute. **Ctrl+C** in that terminal stops everything.

Leave out `--hub` if you will not show a second worker. No internet is needed once the files
are on the disk.

Second terminal, for the trusted worker on the same laptop:

```
scripts/demo.sh worker
```

The script checks the model files and databases, fetches or builds what is missing, resets
the three SAMPLE cases so their hearing dates fall around today, and writes model logs to
`data/demo/chat.log` and `data/demo/embedding.log`.

## 2. Check before the committee arrives

- The top of the app says the model is online.
- Ask one question (it warms the model).
- Close other programs that use the GPU: the chat model needs about 5.5 GB of the 6 GB.
  `nvidia-smi` shows what is using it.

## 3. What to show, in order (about 8 minutes)

Times are from this laptop (RTX 4050 6 GB).

| Step | Page | Do | Say |
|---|---|---|---|
| 1 | Research | "Can a civil servant be dismissed without a regular inquiry when he denies the charges?" (about 1 min) | Every statement cites a source that was actually retrieved; others are dropped. |
| 2 | Research | Click a cited judgment | Graph links, points for determination, each side's arguments, named entities, how later judgments treated it. |
| 3 | Research | "1. Is a departmental appeal necessary before appealing to the Tribunal? 2. Within how many days must the appeal to the Tribunal be filed?" (about 1.5 min) | Each part is a job; the Cluster page shows which worker ran it. |
| 4 | Cluster | Show the two workers | Only devices the owner adds, each with its own token. |
| 5 | My cases | Open SAMPLE A. Khan, "Generate analysis" on the hearing with remarks (about 2 min) | The judge's remarks become the research question; the document is saved with the case. |
| 6 | My cases, Research | Point at the reminder banner; on Research, "+ Add case papers" and upload `docs/demo/sample_papers.pdf` | Files are read on this laptop only. |
| 7 | Results | Scroll the tables | Graph RAG against the LLM alone and ordinary RAG; NER scores. |

To show a device leaving (optional): while a numbered three-part question is running, close
the worker's terminal. Its job goes back to the queue after about 45 seconds and this laptop
finishes it (rehearsed: the answer took about 200 s).

"Read whole file" (the RLM, committee question 5) needs case papers; with the sample PDF it
takes about a minute.

Start step 5 before talking through step 4 if time is short. A recorded walk-through, if the
laptop misbehaves: `docs/demo/mvp_demo.mp4` (2:43, model waits fast-forwarded; re-record with
`~/envs/main/bin/python docs/tools/record_demo.py` while the demo and a worker are running).

The sample cases are invented. Say so.

An answer may cite the repealed Efficiency and Discipline Rules, 1973: it is shown with a
"law since" note, because old appeals are still decided under the law of their time (D-008).

## 4. A second laptop (optional)

On the hub, find its address (`ip -4 -br addr`), allow port 8000 from the local network only
if a firewall is on, and add the device (the token is printed once):

```
python -m fstlegal.cluster.hub add-device laptop-2 --cidr 192.168.1.0/24   # your network
```

On the other laptop (clone of the repo, `pip install -e .`):

```
python scripts/fetch_runtime.py llama_cpp qwen3_8b
python scripts/serve.py chat          # on a 4 GB card set gpu_layers = 20 in config/runtime.toml
FSTLEGAL_TOKEN=<token> python -m fstlegal.cluster.remote_worker \
    --hub http://<hub address>:8000 --name laptop-2
```

It must run the same model file as the hub, or the hub refuses it. Traffic is plain HTTP, so
use a network you control. A run across two laptops has not been tried yet: rehearse it
before showing it.

## 5. Rebuild from nothing

On a fresh clone, with internet once:

```
source ~/envs/main/bin/activate
pip install -e ".[dev,app]"
python scripts/fetch_runtime.py llama_cpp qwen3_8b embedding
python -m fstlegal.corpus.build            # data/build/corpus.db (about 40 s)
python -m fstlegal.corpus.structure        # sections, arguments, treatment (about 1 min)

# named entities (its own environment, because torch is large)
python3 -m venv .venv-ner
.venv-ner/bin/pip install -e ".[ner]"
.venv-ner/bin/python -m fstlegal.corpus.ner train      # fetches the annotated set; GPU free
.venv-ner/bin/python -m fstlegal.corpus.ner extract    # data/build/entities.db

scripts/demo.sh --hub
```

The first hybrid start also builds the vector index if it is missing, which takes a long
time on the CPU; copy `data/build/*.npz` from this laptop instead. Re-run `structure` and
`extract` after rebuilding the corpus. Without them the app still starts; those panels are
empty.

## 6. If something goes wrong

| Symptom | Do |
|---|---|
| `chat failed to start` | Read `data/demo/chat.log`. Usually the GPU is busy: close what `nvidia-smi` lists. |
| "already running on :8080" but the answers are odd | An old server is still up: `pkill -f '[l]lama-server'`, then start again. |
| The page will not open | It listens on 127.0.0.1 only: use this laptop's browser. |
| Worker says the hub does not trust it | Delete `data/demo/worker.token` and run `scripts/demo.sh worker` again (it registers a new device). |
| Everything is slow | Plug in the charger; laptops throttle the GPU on battery. |

Check the code itself with `pytest -m "not model"` and `ruff check fstlegal tests`.
