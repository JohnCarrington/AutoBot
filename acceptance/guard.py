"""Isolation guard for offline replays: imported first. Refuses every network connection and every write
(or delete/rename/mkdir) to a path under /opt/autobot or /home/autobot (other than the sandbox)."""
import builtins, functools, io, os, socket

PROTECTED = ("/opt/autobot", "/home/autobot")
SANDBOX = os.environ["REGR_SANDBOX"]
# Extra folders a runner may write its own results to (colon-separated), e.g. out/<cfg>/ or rebuilt/.
ALLOW = [os.path.realpath(p) for p in os.environ.get("REGR_ALLOW", "").split(":") if p]


def _bad(path):
    try:
        p = os.fspath(path)
    except TypeError:
        return False
    if isinstance(p, bytes):
        p = os.fsdecode(p)
    if isinstance(p, int):
        return False
    return _bad_path(os.path.abspath(p))


@functools.lru_cache(None)
def _real_folder(p):
    return os.path.realpath(p)


@functools.lru_cache(200000)
def _bad_path(p):
    p = os.path.realpath(p) if os.path.islink(p) else os.path.join(_real_folder(os.path.dirname(p)), os.path.basename(p))
    for ok in [os.path.realpath(SANDBOX)] + ALLOW:
        if p == ok or p.startswith(ok + os.sep):
            return False
    return p.startswith(PROTECTED)


def _refuse(what, path):
    raise PermissionError(f"REGR GUARD: {what} refused for {path}")


def _net(*a, **k):
    raise PermissionError("REGR GUARD: network refused")


socket.socket.connect = _net
socket.socket.connect_ex = _net
socket.create_connection = _net
socket.getaddrinfo = _net

_open = io.open


def guarded_open(file, mode="r", *a, **k):
    if isinstance(file, (str, bytes, os.PathLike)) and any(c in mode for c in "wax+") and _bad(file):
        _refuse("open " + mode, file)
    return _open(file, mode, *a, **k)


builtins.open = guarded_open
io.open = guarded_open

_osopen = os.open


def guarded_osopen(path, flags, *a, **k):
    if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND | os.O_TRUNC) and _bad(path):
        _refuse("os.open", path)
    return _osopen(path, flags, *a, **k)


os.open = guarded_osopen


def _wrap1(name):
    f = getattr(os, name)

    def g(path, *a, **k):
        if _bad(path):
            _refuse(name, path)
        return f(path, *a, **k)
    setattr(os, name, g)


def _wrap2(name):
    f = getattr(os, name)

    def g(src, dst, *a, **k):
        if _bad(src) or _bad(dst):
            _refuse(name, f"{src} -> {dst}")
        return f(src, dst, *a, **k)
    setattr(os, name, g)


for n in ("remove", "unlink", "rmdir", "mkdir", "makedirs", "truncate", "chmod", "utime"):
    _wrap1(n)
for n in ("rename", "replace", "link", "symlink"):
    _wrap2(n)
