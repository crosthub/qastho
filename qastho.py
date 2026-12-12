#qastho.py - Gabriel Yoan L. Cortez V2.00
import sys
import os
import re
import json
import time
import shutil
import hashlib
import difflib
import tempfile
from datetime import datetime

# ---------- messages ----------
# Short labels. The number is the position in the list + 100 and is kept in memory.txt.
Success = ["Done", "Searched", "Snapshot saved", "Restored", "Created", "Dry run"]
Failure = ["Unknown error", "Not found", "Wrong usage", "No match", "Not text",
           "Nothing to undo", "Outside workspace", "Name is ambiguous", "Already exists",
           "Edited by hand", "Protected file", "Too large", "Changed mid-run", "Rolled back", "Can't write"]
Warning = ["Continue?", "Cancelled"]
KINDS = [(Success, "ok", "Success"), (Failure, "bad", "Failure"), (Warning, "warn", "Warning")]

# ---------- settings ----------
ROOT = os.path.realpath(os.environ.get("QASTHO_ROOT") or os.getcwd())
MANAGER = os.path.dirname(os.path.realpath(os.path.abspath(__file__)))
MEMORY = os.path.join(MANAGER, "memory.txt")
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".expo", "Sources"}
SKIP_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".svg", ".mp3", ".wav", ".ogg",
            ".mp4", ".mov", ".webm", ".ttf", ".otf", ".woff", ".woff2", ".zip", ".pdf", ".lock"}
SKIP_FILES = {"package-lock.json"}
PROTECTED_DIRS = {".git"}          # never edited, even by exact path
MAX_BYTES = 5 * 1024 * 1024        # bigger files are refused
BIG_CHANGE = 50                    # more changes than this always ask, even with -y
MAX_SHOWN = 5                      # lines of a result list that are echoed
PREVIEW = 4                        # changed lines shown before an edit
MIN_TIME = 0.0 if os.environ.get("QASTHO_FAST") else 0.8
BAR_WIDTH = 22
BAR = None
RESULT = None
LATER = []
MORE = 0            # results that were counted but not kept for the list
SHOW_LIMIT = MAX_SHOWN


# ---------- look ----------
def _can(text):
  try:
    text.encode(sys.stdout.encoding or "ascii")
    return True
  except (UnicodeEncodeError, LookupError):
    return False

if _can("█▏⠋✔✘·▕"):
  SPIN, EIGHTHS, TRACK, LEFT, RIGHT = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏", " ▏▎▍▌▋▊▉█", "·", "▕", "▏"
  ICON = {"ok": "✔", "bad": "✘", "warn": "–"}
else:
  SPIN, EIGHTHS, TRACK, LEFT, RIGHT = "|/-\\", " =", "-", "[", "]"
  ICON = {"ok": "+", "bad": "x", "warn": "-"}

def clean(text):
  """Printable text only, so a file can't send escape codes to the terminal."""
  return re.sub(r"[\x00-\x08\x0a-\x1f\x7f-\x9f]", "?", str(text).replace("\t", " "))

def now():
  return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ---------- memory.txt (history and undo journal) ----------
def append_memory(line):
  fd = os.open(MEMORY, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)  # private: it holds file copies
  with os.fdopen(fd, "a", encoding="utf-8") as f:
    f.write(line)

def remember(cmd, message, extra=""):
  """One line per attempt, so every change can be traced."""
  cmd = clean(cmd).lstrip("#")  # a command can't pose as a journal entry
  append_memory(f"[{now()}] {cmd} -> {message}" + (f" ({clean(extra)})" if extra else "") + "\n")


# ---------- output ----------
def show(text=""):
  """Part of a result list. Printed under the result line."""
  LATER.append(text)

def say(text):
  """Print right now. The bar line is wiped first so nothing overlaps."""
  if BAR:
    BAR.clear()
  print(clean(text))

def flush():
  global MORE
  for t in LATER[:SHOW_LIMIT]:
    print("    " + clean(t)[:100])
  extra = MORE + max(0, len(LATER) - SHOW_LIMIT)
  if extra:
    print(f"    +{extra} more")
  LATER.clear()
  MORE = 0

def step(p):
  if BAR:
    BAR.set(p)

class Bar:
  """The one progress bar every command uses: a spinner, a smooth bar and a percent.
  It glides to the real progress and is replaced by the one-line result."""
  def __init__(self, label):
    self.label = label
    self.t0 = time.time()
    self.shown = 0.0
    self.open = False
    self.tick = 0
    self.tty = sys.stdout.isatty()

  def draw(self, p):
    self.shown = p
    if not self.tty:
      return
    cols = shutil.get_terminal_size((60, 20)).columns
    w = min(BAR_WIDTH, max(8, cols - 24))
    cells = p * w
    full = int(cells)
    bar = EIGHTHS[-1] * full
    if full < w:
      bar += EIGHTHS[int((cells - full) * (len(EIGHTHS) - 1))]
    bar = bar.ljust(w, TRACK) if TRACK != "-" or full >= w else bar.ljust(w, "-")
    self.tick += 1
    spin = SPIN[self.tick % len(SPIN)]
    line = f"{spin} {LEFT}{bar}{RIGHT} {int(round(p * 100)):3d}%  {self.label}"
    sys.stdout.write("\r" + line[:cols - 1].ljust(cols - 1))
    sys.stdout.flush()
    self.open = True

  def set(self, p):
    p = min(1.0, max(p, self.shown))
    start_p, start_t = self.shown, time.time()
    deadline = max(self.t0 + p * MIN_TIME, start_t)
    if deadline <= start_t and int(p * 100) == int(start_p * 100):
      self.shown = p
      return
    while True:
      t = time.time()
      if t >= deadline:
        break
      self.draw(start_p + (p - start_p) * (t - start_t) / (deadline - start_t))
      time.sleep(0.02)
    self.draw(p)

  def clear(self):
    if self.open:
      cols = shutil.get_terminal_size((60, 20)).columns
      sys.stdout.write("\r" + " " * (cols - 1) + "\r")
      sys.stdout.flush()
      self.open = False

def out(group, code, extra="", cmd=None):
  """Record the result line (printed once the command ends). True when it's a success."""
  global RESULT
  kind, word = next((k, w) for g, k, w in KINDS if g is group)
  RESULT = (kind, group[code], extra)
  if cmd is not None:
    remember(cmd, f"{word} {100 + code} {group[code]}", extra)
  return group is Success

def result_line():
  if not RESULT:
    return ""
  kind, label, extra = RESULT
  return clean(f"{ICON[kind]} {label}" + (f"  {extra}" if extra else ""))


# ---------- text helpers ----------
def split(text, n):
  """Split on | and drop one space on each side of it: 'a | b' == 'a|b'."""
  return re.split(r" ?\| ?", text, maxsplit=n - 1)

def unesc(s):
  return s.replace("\\n", "\n").replace("\\t", "\t").replace("\\p", "|")

def take_flags(text):
  """-y (skip the question) and -n (preview only) at the end of a command."""
  flags, parts = set(), text.rstrip().split(" ")
  while len(parts) > 1 and parts[-1] in ("-y", "-n"):
    flags.add(parts.pop()[1])
  return " ".join(parts), flags

def sha(text):
  return hashlib.sha1(text.encode("utf-8")).hexdigest()


# ---------- files and safety ----------
class QError(Exception):
  def __init__(self, group, code, extra=""):
    super().__init__(group[code])
    self.group, self.code, self.extra = group, code, extra

def inside(path):
  """Real location (symlinks followed) must be inside the workspace."""
  r = os.path.realpath(path)
  return r == ROOT or r.startswith(ROOT + os.sep)

def protected(path):
  r = os.path.realpath(path)
  if r == MEMORY:
    return True
  parts = os.path.relpath(r, ROOT).split(os.sep) if inside(r) else []
  return any(p in PROTECTED_DIRS for p in parts)

def rel(path):
  return os.path.relpath(path, ROOT)

def walk_files():
  for dp, dn, fn in os.walk(ROOT):
    dn[:] = [d for d in dn if d not in SKIP_DIRS]
    for f in fn:
      path = os.path.join(dp, f)
      if f in SKIP_FILES or os.path.splitext(f)[1].lower() in SKIP_EXT:
        continue
      if os.path.realpath(path) == MEMORY or not inside(path):
        continue
      yield path

def resolve(name, edit=False, plan=None):
  """Find a file by path or by bare name anywhere in the workspace."""
  name = name.strip()
  direct = os.path.join(ROOT, name)
  if plan is not None and name and os.path.abspath(direct) in plan.cur:
    p = os.path.abspath(direct)
  elif name and os.path.isfile(direct):
    if not inside(direct):
      raise QError(Failure, 6, name)
    p = os.path.abspath(direct)
  else:
    hits = [q for q in walk_files() if os.path.basename(q) == os.path.basename(name)]
    if not hits:
      raise QError(Failure, 1, name)
    if len(hits) > 1:
      raise QError(Failure, 7, "-> " + ", ".join(rel(h) for h in hits[:5]))
    p = hits[0]
  if edit and protected(p):
    raise QError(Failure, 10, rel(p))
  return p

def load(path):
  """(text, line ending). CRLF files are edited as plain text and saved back as CRLF."""
  name = os.path.basename(path)
  if os.path.getsize(path) > MAX_BYTES:
    raise QError(Failure, 11, name)
  with open(path, "rb") as f:
    raw = f.read()
  try:
    if b"\0" in raw:
      raise UnicodeDecodeError("utf-8", b"", 0, 1, "binary")
    s = raw.decode("utf-8")
  except UnicodeDecodeError:
    raise QError(Failure, 4, name)
  if "\r\n" in s and s.count("\n") == s.count("\r\n"):
    return s.replace("\r\n", "\n"), "\r\n"
  return s, "\n"

def read(path):
  return load(path)[0]

def write(path, text, eol="\n"):
  """Safe save: write a temp file next to it, then swap it in. A crash can't leave half a file."""
  target = os.path.realpath(path)
  data = text.replace("\n", eol) if eol != "\n" else text
  fd, tmp = tempfile.mkstemp(dir=os.path.dirname(target), prefix=".qastho-")
  try:
    with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
      f.write(data)
      f.flush()
      os.fsync(f.fileno())
    if os.path.exists(target):
      shutil.copymode(target, tmp)
    os.replace(tmp, target)
  except BaseException:
    try:
      os.remove(tmp)
    except OSError:
      pass
    raise


# ---------- undo journal ----------
def reverse_patch(after, before):
  """Only the lines that differ: [[start, end, old_lines], ...] on the new text."""
  a = after.splitlines(keepends=True)
  b = before.splitlines(keepends=True)
  pre = 0
  while pre < len(a) and pre < len(b) and a[pre] == b[pre]:
    pre += 1
  suf = 0
  while suf < len(a) - pre and suf < len(b) - pre and a[-1 - suf] == b[-1 - suf]:
    suf += 1
  am, bm = a[pre:len(a) - suf], b[pre:len(b) - suf]
  if len(am) * len(bm) > 4000000:
    return [[pre, len(a) - suf, bm]]
  ops = difflib.SequenceMatcher(None, am, bm, autojunk=False).get_opcodes()
  return [[i1 + pre, i2 + pre, bm[j1:j2]] for tag, i1, i2, j1, j2 in ops if tag != "equal"]

def entries():
  """Every journal entry in memory.txt, oldest -> newest, as (id, entry, used)."""
  if not os.path.isfile(MEMORY):
    return []
  found, used = [], set()
  with open(MEMORY, encoding="utf-8") as f:
    for line in f:
      m = re.match(r"^\[[^\]]*\] #(\d+) (UNDO|USED)(?: (.*))?$", line.rstrip("\n"))
      if not m:
        continue
      if m.group(2) == "USED":
        used.add(m.group(1))
        continue
      try:
        d = json.loads(m.group(3))
        if "t" in d:
          d = {"f": d["f"], "full": d["t"]}
        found.append((m.group(1), d))
      except (ValueError, KeyError):
        pass
  return [(uid, d, uid in used) for uid, d in found]

def journal(path, before, after=None, group=None):
  """First time a file is touched: save its full text. After that: save only
  the changed lines. Every entry keeps a hash of the new text, so undo can
  tell if someone edited the file by hand in between."""
  uid = datetime.now().strftime("%Y%m%d%H%M%S%f")
  name = rel(path)
  first = not any(d["f"] == name for _, d, _ in entries())
  if before is None or after is None or first:
    entry = {"f": name, "full": before}
    if after is not None:
      entry["h"] = sha(after)
  else:
    entry = {"f": name, "d": reverse_patch(after, before), "h": sha(after)}
  if group:
    entry["g"] = group  # entries of one batch undo together
  append_memory(f"[{now()}] #{uid} UNDO " + json.dumps(entry) + "\n")
  return uid

def pending():
  """Undo entries not used yet, oldest -> newest, as (id, entry)."""
  return [(uid, d) for uid, d, used in entries() if not used]

def mark_used(uid):
  append_memory(f"[{now()}] #{uid} USED\n")

# ---------- all-or-nothing changes ----------
class Plan:
  """Every change is worked out in memory first. The disk is only touched when
  the whole plan is valid, so one bad step means nothing is written."""
  def __init__(self):
    self.cur, self.orig, self.count, self.notes = {}, {}, 0, []

  def has(self, p):
    return p in self.cur or os.path.lexists(p)

  def get(self, p):
    return self.cur[p] if p in self.cur else load(p)

  def put(self, p, text, eol):
    if p not in self.orig:
      self.orig[p] = load(p) if os.path.isfile(p) else None
    self.cur[p] = (text, eol)

  def changes(self):
    """(path, before, after, eol) for files that really change."""
    found = []
    for p, (text, eol) in self.cur.items():
      o = self.orig[p]
      if o is None or o[0] != text:
        found.append((p, None if o is None else o[0], text, eol))
    return found

def missing_dirs(d):
  found = []
  while not os.path.isdir(d):
    found.append(d)
    d = os.path.dirname(d)
  return found  # deepest first

def prune_dirs(p):
  d = os.path.dirname(p)
  while d != ROOT and inside(d) and os.path.isdir(d) and not os.listdir(d):
    os.rmdir(d)
    d = os.path.dirname(d)

def can_write(p):
  """A real test: make and remove a temp file where the change will go."""
  d = os.path.dirname(p)
  while not os.path.isdir(d):
    d = os.path.dirname(d)
  if os.path.isfile(p) and not os.access(os.path.realpath(p), os.W_OK):
    return False
  try:
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".qastho-")
    os.close(fd)
    os.remove(tmp)
    return True
  except OSError:
    return False

def transact(actions):
  """actions: [(path, new text or None to delete, line ending)].
  Every target is tested first. If a write still fails, every file already
  written goes back to how it was."""
  for p, _, _ in actions:
    if not can_write(p):
      raise QError(Failure, 14, f"{rel(p)} - nothing written")
  saved = []
  try:
    for p, new, eol in actions:
      old = load(p) if os.path.isfile(p) else None
      saved.append((p, old, missing_dirs(os.path.dirname(p))))
      if new is None:
        if old is not None:
          os.remove(p)
          prune_dirs(p)
      else:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        write(p, new, eol)
  except BaseException as err:
    stuck = []
    for p, old, made in reversed(saved):
      try:
        if old is None:
          if os.path.isfile(p):
            os.remove(p)
          for d in made:
            if os.path.isdir(d) and not os.listdir(d):
              os.rmdir(d)
        else:
          os.makedirs(os.path.dirname(p), exist_ok=True)
          write(p, old[0], old[1])
      except Exception:
        stuck.append(rel(p))
    if stuck:
      raise QError(Failure, 13, "restore failed for " + ", ".join(stuck) + " - originals are in memory.txt")
    if isinstance(err, QError):
      raise
    if isinstance(err, Exception):
      raise QError(Failure, 13, f"{type(err).__name__}: {err} - everything restored")
    raise QError(Warning, 1, "stopped - everything restored")

def apply_plan(plan, group=None):
  changes = plan.changes()
  for p, before, _, _ in changes:  # still exactly what we planned from?
    if (load(p)[0] if os.path.isfile(p) else None) != before:
      raise QError(Failure, 12, rel(p))
  uids = [journal(p, before, after, group) for p, before, after, _ in changes]
  try:
    transact([(p, after, eol) for p, _, after, eol in changes])
  except BaseException:
    for u in uids:
      mark_used(u)
    raise
  return len(changes)


# ---------- asking and previewing ----------
def confirm(question):
  try:
    return input(f"? {question} [y/N] ").strip().lower() in ("y", "yes")
  except (EOFError, KeyboardInterrupt):
    print()
    return False

def show_preview(changes):
  """A few changed lines (one file) or one line per file (several), before anything happens."""
  if BAR:
    BAR.clear()
  if len(changes) == 1:
    p, before, after, _ = changes[0]
    after_lines, rows = after.splitlines(), []
    for i1, i2, old in reverse_patch(after, before or ""):
      for l in old:
        rows.append(f"  L{i1 + 1} - " + l.rstrip("\r\n")[:70])
      for l in after_lines[i1:i2]:
        rows.append(f"  L{i1 + 1} + " + l[:70])
    for r in rows[:PREVIEW]:
      print(clean(r))
    if len(rows) > PREVIEW:
      print(f"  ... +{len(rows) - PREVIEW} more line(s)")
    return
  for p, before, after, _ in changes[:PREVIEW]:
    n = "new file" if before is None else f"{len(reverse_patch(after, before))} spot(s) changed"
    print(clean(f"  {rel(p)}  {n}"))
  if len(changes) > PREVIEW:
    print(f"  ... +{len(changes) - PREVIEW} more file(s)")

def finish(plan, flags, cmd, meta):
  """Shared by every edit and by batch: preview, dry run, question, then all-or-nothing save."""
  changes = plan.changes()
  if not changes:
    raise QError(Failure, 3, "nothing would change")
  if BAR:
    BAR.clear()
  for n in plan.notes:
    print("! " + clean(n))
  show_preview(changes)
  what = meta["what"]
  if "n" in flags:
    return out(Success, 5, f"would {meta['present']} {what} - nothing written", cmd)
  risky = meta.get("force") or plan.count > BIG_CHANGE
  if (meta.get("ask", True) and "y" not in flags) or risky:
    if "y" in flags:
      print("! That's a big change, so -y is ignored.")
    if not confirm(f"{meta['present'].capitalize()} {what}?"):
      return out(Warning, 1, "", cmd)
  step(0.7)
  group = datetime.now().strftime("g%Y%m%d%H%M%S%f") if len(changes) > 1 else None
  apply_plan(plan, group)
  step(0.9)
  return out(Success, 0, f"{meta['past']} {what}", cmd)


# ---------- commands ----------
def c_find(rest, cmd):
  global MORE
  parts = split(rest, 2)
  if len(parts) == 2:
    targets, needle = [resolve(parts[0])], unesc(parts[1].strip())
  else:
    targets, needle = list(walk_files()), unesc(rest.strip())
  if not needle:
    raise QError(Failure, 2, "find <text>  or  find <file> | <text>")
  step(0.2)
  total, files = 0, set()
  for idx, p in enumerate(targets, 1):
    step(0.2 + 0.75 * idx / len(targets))
    try:
      lines = read(p).splitlines()
    except (QError, OSError):
      continue
    for i, line in enumerate(lines, 1):
      if needle in line:
        total += 1
        files.add(p)
        if total <= MAX_SHOWN:
          show(f"{rel(p)}:{i}  {line.strip()[:70]}")
  if total == 0:
    raise QError(Failure, 3, f"'{needle}'")
  MORE = max(0, total - MAX_SHOWN)
  return out(Success, 1, f"{total} in {len(files)} file(s) for '{needle}'", cmd)

def op_replace(body, plan):
  parts = split(body, 3)
  if len(parts) != 3:
    raise QError(Failure, 2, "replace <file> | <old> | <new>")
  p = resolve(parts[0], edit=True, plan=plan)
  old, new = unesc(parts[1]), unesc(parts[2])
  if old == "":
    raise QError(Failure, 2, "the old text can't be empty")
  text, eol = plan.get(p)
  n = text.count(old)
  if n == 0:
    raise QError(Failure, 3, f"'{old}' is not in {rel(p)}")
  if old == new:
    raise QError(Failure, 3, "old and new text are the same")
  plan.put(p, text.replace(old, new), eol)
  plan.count += n
  return {"past": "replaced", "present": "replace", "what": f"{n} in {rel(p)}"}

def op_append(body, plan):
  parts = split(body, 2)
  if len(parts) != 2:
    raise QError(Failure, 2, "append <file> | <text>")
  p = resolve(parts[0], edit=True, plan=plan)
  before, eol = plan.get(p)
  text = before + "\n" if before and not before.endswith("\n") else before
  plan.put(p, text + unesc(parts[1]) + "\n", eol)
  plan.count += 1
  return {"past": "appended", "present": "append", "what": f"to {rel(p)}", "ask": False}

def op_delete(body, plan):
  parts = split(body, 2)
  if len(parts) != 2:
    raise QError(Failure, 2, "delete <file> | <text>  (removes lines containing the text)")
  p = resolve(parts[0], edit=True, plan=plan)
  needle = unesc(parts[1])
  if needle == "":
    raise QError(Failure, 2, "the text can't be empty")
  text, eol = plan.get(p)
  lines = text.splitlines(keepends=True)
  keep = [l for l in lines if needle not in l]
  gone = len(lines) - len(keep)
  if gone == 0:
    raise QError(Failure, 3, f"no line in {rel(p)} has '{needle}'")
  emptied = len(keep) == 0
  if emptied:
    plan.notes.append(f"This would leave {rel(p)} empty.")
  plan.put(p, "".join(keep), eol)
  plan.count += gone
  return {"past": "deleted", "present": "delete", "what": f"{gone} line(s) from {rel(p)}", "force": emptied}

def op_create(body, plan):
  parts = split(body, 2)
  name = parts[0].strip()
  if not name or name.endswith(("/", os.sep)):
    raise QError(Failure, 2, "create <file>  or  create <file> | <text>")
  text = unesc(parts[1]) if len(parts) == 2 else ""
  text += "\n" if text and not text.endswith("\n") else ""
  p = os.path.abspath(os.path.join(ROOT, name))
  if not inside(p) or p == ROOT:
    raise QError(Failure, 6, name)
  if protected(p):
    raise QError(Failure, 10, name)
  if plan.has(p):
    raise QError(Failure, 8, rel(p))
  if len(text.encode("utf-8")) > MAX_BYTES:
    raise QError(Failure, 11, name)
  plan.put(p, text, "\n")
  plan.count += 1
  return {"past": "created", "present": "create", "what": rel(p), "ask": False}

def single(op):
  """One edit is a batch of one: same plan, same checks, same all-or-nothing save."""
  def run_(rest, cmd):
    body, flags = take_flags(rest)
    plan = Plan()
    step(0.3)
    meta = op(body, plan)
    step(0.5)
    return finish(plan, flags, cmd, meta)
  return run_

c_replace, c_append, c_delete, c_create = single(op_replace), single(op_append), single(op_delete), single(op_create)

OPS = {"replace": op_replace, "append": op_append, "delete": op_delete, "create": op_create}
BATCH = {"ops": [], "flags": set()}

def collect_batch():
  """Type edits, then go. Nothing runs until go."""
  print("Batch: type replace / append / delete / create lines.")
  print("Then: go  (go -n previews, go -y skips the question)  or  cancel")
  lines = []
  while True:
    try:
      line = input("+: ").strip()
    except (EOFError, KeyboardInterrupt):
      print()
      return None, set()
    name = line.split(" ", 1)[0].lower()
    if name == "cancel":
      return None, set()
    if name == "go":
      return lines, take_flags(line)[1]
    if line and name not in OPS:
      print(f"  '{clean(name)[:20]}' can't go in a batch")
    elif line:
      lines.append(line)

def c_batch(rest, cmd):
  """Plan every step first. If any one fails, nothing is written."""
  plan, metas, ops = Plan(), [], BATCH["ops"]
  for i, line in enumerate(ops, 1):
    name, _, body = line.partition(" ")
    body, f = take_flags(body)
    try:
      if f:
        raise QError(Failure, 2, "put -y or -n on go, not on a line")
      metas.append(OPS[name.lower()](body, plan))
    except QError as e:
      detail = f"op {i} ({name.lower()})" + (f": {e.extra}" if e.extra else "")
      raise QError(e.group, e.code, detail + " - nothing written")
    step(0.1 + 0.5 * i / len(ops))
  meta = {"past": "applied", "present": "apply", "ask": True,
          "what": f"{len(ops)} op(s) to {len(plan.changes())} file(s)",
          "force": any(m.get("force") for m in metas)}
  return finish(plan, BATCH["flags"], cmd, meta)

def c_backup(rest, cmd):
  """Snapshot a file into memory.txt so undo can return to this version."""
  p = resolve(rest)
  step(0.4)
  text = read(p)
  step(0.7)
  uid = journal(p, text)
  step(0.9)
  return out(Success, 2, f"{rel(p)} (#{uid})", cmd)

def c_undo(rest, cmd):
  """undo           -> reverse the last thing Qastho changed
  undo <file>    -> reverse the last change to that file
  A batch comes back as one: all of it, or (if anything is unsafe) none of it."""
  want = None
  if rest.strip():
    try:
      want = rel(resolve(rest))
    except QError:
      want = os.path.normpath(rest.strip())
  step(0.3)
  todo = [e for e in pending() if want is None or e[1]["f"] == want]
  step(0.5)
  if not todo:
    raise QError(Failure, 5, want or "")
  uid, e = todo[-1]
  g = e.get("g")
  group = [(u, x) for u, x in reversed(pending()) if x.get("g") == g] if g else [(uid, e)]
  actions = []
  for u, x in group:  # test every file first
    f = x["f"]
    p = os.path.abspath(os.path.join(ROOT, f))
    if not inside(p):
      raise QError(Failure, 6, f)
    if protected(p):
      raise QError(Failure, 10, f)
    exists = os.path.isfile(p)
    current, eol = load(p) if exists else (None, "\n")
    if "d" in x:
      if not exists:
        raise QError(Failure, 1, f)
      if sha(current) != x["h"]:
        raise QError(Failure, 9, f"{f} - can't undo safely, nothing changed")
      lines = current.splitlines(keepends=True)
      for i1, i2, old in reversed(x["d"]):
        lines[i1:i2] = old
      actions.append((p, "".join(lines), eol))
    else:
      if "h" in x and exists and sha(current) != x["h"]:
        raise QError(Failure, 9, f"{f} - can't undo safely, nothing changed")
      actions.append((p, x["full"], eol))
  step(0.7)
  transact(actions)
  for u, _ in group:
    mark_used(u)
  step(0.9)
  if len(group) > 1:
    return out(Success, 3, f"{len(group)} files from one batch", cmd)
  return out(Success, 3, f"{e['f']} (#{uid})", cmd)

def c_list(rest, cmd):
  global MORE
  step(0.4)
  files = sorted(rel(p) for p in walk_files())
  step(0.8)
  for f in files[:MAX_SHOWN]:
    show(f)
  MORE = max(0, len(files) - MAX_SHOWN)
  return out(Success, 0, f"{len(files)} file(s) in the workspace")

def c_log(rest, cmd):
  global SHOW_LIMIT
  step(0.3)
  if not os.path.isfile(MEMORY):
    return out(Success, 0, "memory.txt is empty")
  n = int(rest) if rest.strip().isdigit() else MAX_SHOWN
  with open(MEMORY, encoding="utf-8") as f:
    shown = [l for l in f.read().splitlines() if " UNDO " not in l and " USED" not in l]
  step(0.7)
  SHOW_LIMIT = n
  for line in shown[-n:]:
    LATER.append(line)
  return out(Success, 0, f"last {min(n, len(shown))} of {len(shown)}")

HELP = [
  ("Search", [("find <text>", "search every file"),
              ("find <file> | <text>", "search one file"),
              ("list", "show the files Qastho sees")]),
  ("Edit", [("create <file> | <text>", "make a new file (text optional)"),
            ("replace <file> | <old> | <new>", "replace every match"),
            ("append <file> | <text>", "add a line at the end"),
            ("delete <file> | <text>", "remove lines containing text"),
            ("batch", "several edits: all done, or none")]),
  ("Safety", [("undo [file]", "reverse the last change"),
              ("backup <file>", "save a snapshot"),
              ("log [n]", "show recent history")]),
  ("Other", [("help", "show this screen"),
             ("#", "quit")]),
]
TIPS = ["batch plans every step first; if one fails nothing is written",
        "-n at the end of an edit only previews it, nothing is written",
        "-y at the end of an edit skips the question",
        "\\n and \\t make a new line or tab, \\p types a |"]

def c_help(rest, cmd):
  width = max(len(u) for _, rows in HELP for u, _ in rows)
  print()
  print("  QASTHO  find, change and undo")
  for title, rows in HELP:
    print()
    print("  " + title.upper())
    for usage, text in rows:
      print("    " + usage.ljust(width) + "  " + text)
  print()
  for t in TIPS:
    print("  * " + t)
  print()
  return True

COMMANDS = {"find": c_find, "replace": c_replace, "append": c_append,
            "delete": c_delete, "backup": c_backup, "undo": c_undo,
            "create": c_create, "batch": c_batch, "list": c_list, "log": c_log, "help": c_help}
QUIET = {"list", "log", "help"}


def run(line):
  global BAR, RESULT, MORE, SHOW_LIMIT
  line = line.strip()
  name, _, rest = line.partition(" ")
  name = name.lower()
  RESULT = None
  LATER.clear()
  MORE, SHOW_LIMIT = 0, MAX_SHOWN
  if name not in COMMANDS:
    out(Failure, 2, f"'{clean(name)[:30]}' is not a command. Type help.", line)
    print(result_line())
    return False
  if name == "help":
    return COMMANDS[name](rest, None)
  if name == "batch":
    ops, flags = collect_batch()
    if not ops:
      out(Warning, 1, "batch dropped" if ops is None else "batch was empty")
      print(result_line())
      return False
    BATCH["ops"], BATCH["flags"] = ops, flags
    line = "batch " + " ;; ".join(ops)
  BAR = Bar(name)
  ok = False
  try:
    BAR.set(0.1)
    ok = COMMANDS[name](rest, None if name in QUIET else line)
    BAR.set(1.0)
  except QError as e:
    out(e.group, e.code, e.extra, line)
  except KeyboardInterrupt:
    out(Warning, 1, "stopped", line)
  except PermissionError as e:
    out(Failure, 0, f"Permission denied: {e.filename}", line)
  except Exception as e:
    out(Failure, 0, f"{type(e).__name__}: {e}", line)
  BAR.clear()
  BAR = None
  print(result_line())
  flush()
  return ok


if not os.path.isdir(ROOT):
  sys.exit(f"Workspace not found: {ROOT}")
print("Qastho 1.1  https://github.com/crosthub/qastho")
print(f"Workspace: {ROOT}")
if ROOT == os.path.dirname(ROOT) or ROOT == os.path.realpath(os.path.expanduser("~")):
  if not confirm("That's a very broad workspace. Continue?"):
    sys.exit("Stopped. Go into a project folder first, or set QASTHO_ROOT.")

while True:
  try:
    data = input("@: ")
  except (EOFError, KeyboardInterrupt):
    print()
    break
  if data.strip() == "#":
    break
  if data.strip():
    run(data)
