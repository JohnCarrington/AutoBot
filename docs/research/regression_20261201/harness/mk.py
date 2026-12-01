"""Make a sandbox: mk.py <name> <sha> <env-source> [KEY=val ...]
Code = git archive <sha>; settings paths -> sandbox; data = copy of snap/data; switches.env = only the keys the
version's config/switches.py knows, values from <env-source> (secrets never copied), TRADING=off, overrides applied."""
import os, re, shutil, subprocess, sys, ast
HERE = os.path.dirname(os.path.abspath(__file__))
name, sha, envsrc, *over = sys.argv[1:]
sb = os.path.join(HERE, "sb", name)
if os.path.exists(sb):
    shutil.rmtree(sb)
os.makedirs(os.path.join(sb, "code"))
arc = subprocess.run(["git", "-C", "/opt/autobot", "archive", sha], check=True, capture_output=True).stdout
subprocess.run(["tar", "-x", "-C", os.path.join(sb, "code")], input=arc, check=True)
st = os.path.join(sb, "code", "config", "settings.toml")
txt = open(st).read().replace("/opt/autobot/", os.path.join(sb, "root") + "/")
open(st, "w").write(txt)
assert "/opt/autobot" not in txt
shutil.copytree(os.path.join(HERE, "snap", "data"), os.path.join(sb, "root", "data"))
os.makedirs(os.path.join(sb, "root", "logs"))
known = set(re.findall(r'^    "([A-Z0-9_]+)": \(', open(os.path.join(sb, "code", "config", "switches.py")).read(), re.M))
vals = {}
for line in open(envsrc):
    m = re.match(r"^([A-Z0-9_]+)=(.*)$", line.strip())
    if m and m[1] in known:
        vals[m[1]] = m[2]
vals["TRADING"] = "off"
for o in over:
    k, v = o.split("=", 1)
    if v == "DEL":
        vals.pop(k, None)
    elif k in known:
        vals[k] = v
    else:
        print(f"  note: {k} unknown to {sha}, override ignored")
open(os.path.join(sb, "switches.env"), "w").write("".join(f"{k}={v}\n" for k, v in sorted(vals.items())))
print(name, sha, len(vals), "switches")
