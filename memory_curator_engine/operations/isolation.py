"""Isolate a fresh worker before importing application code or opening media."""

import ctypes as c
import errno
import json
import os
import sys
from pathlib import Path


def isolated(command, reads, work=None):
    if sys.platform == "darwin":
        profile = "(version 1)(allow default)(deny network*)(deny file-write*)"
        prefix = ["/usr/bin/sandbox-exec"]
        if work is not None:
            prefix.extend(["-D", "WORK=" + str(work)])
            profile += (
                '(allow file-write* (subpath (param "WORK")) (literal "/dev/null"))'
            )
        return [*prefix, "-p", profile, *command]
    if sys.platform != "linux":
        raise ValueError("unsupported_sandbox")
    return [
        command[0],
        "-IB",
        Path(__file__).resolve(),
        json.dumps([str(p) for p in reads]),
        str(work or ""),
        *command,
    ]


def check(value):
    if value < 0:
        raise RuntimeError("linux_isolation_unavailable")
    return value


def restrict(reads, work):
    # x86-64 Landlock ABI 3 includes TRUNCATE. Never downgrade to write-only checks.
    if os.uname().machine != "x86_64":
        raise RuntimeError("unsupported_sandbox")
    libc = c.CDLL(None)
    sec = c.CDLL("libseccomp.so.2")
    create, add, enforce = 444, 445, 446
    if check(libc.syscall(create, 0, 0, 1)) < 3:
        raise RuntimeError("landlock_abi_3_required")
    handled = c.c_uint64((1 << 15) - 1)
    rules = check(libc.syscall(create, c.byref(handled), 8, 0))
    execute, write, read, listing = 1, 2, 4, 8

    class Beneath(c.Structure):
        _pack_ = 1
        _fields_ = [("access", c.c_uint64), ("fd", c.c_int)]

    def grant(path, access):
        if not path.is_dir():
            access &= execute | write | read | (1 << 14)
        fd = os.open(path, os.O_PATH | os.O_CLOEXEC)
        try:
            check(libc.syscall(add, rules, 1, c.byref(Beneath(access, fd)), 0))
        finally:
            os.close(fd)

    for name in (sys.prefix, sys.base_prefix, "/usr", "/bin", "/lib", "/lib64"):
        grant(Path(name), execute | read | listing)
    for name in (
        "/etc/ld.so.cache",
        "/etc/fonts",
        "/etc/localtime",
        "/dev/urandom",
        "/dev/random",
        "/sys/devices/system/cpu",
        "/proc/cpuinfo",
        "/proc/meminfo",
        "/proc/stat",
        "/proc/self/status",
        "/proc/self/stat",
        "/proc/self/maps",
        "/var/cache/fontconfig",
    ):
        if Path(name).exists():
            grant(Path(name), read | listing)
    grant(Path("/dev/null"), write | read)
    package = Path(__file__).resolve().parents[1]
    for path in reads:
        if Path(path) == package:
            # Python lists the import root before opening a package. Only
            # package files are readable, never sibling checkout contents.
            grant(package.parent, listing)
        grant(Path(path), read | listing)
    if work:
        # No executable creation rights, device nodes, links or UNIX sockets.
        grant(
            Path(work),
            read | listing | write | sum(1 << i for i in (4, 5, 7, 8, 13, 14)),
        )
    check(libc.prctl(38, 1, 0, 0, 0))
    check(libc.syscall(enforce, rules, 0))
    os.close(rules)
    sec.seccomp_init.restype = c.c_void_p
    ctx = c.c_void_p(sec.seccomp_init(0x7FFF0000))
    if not ctx:
        raise RuntimeError("seccomp_unavailable")
    for name in (
        b"socket",
        b"connect",
        b"io_uring_setup",
        b"ptrace",
        b"process_vm_readv",
        b"process_vm_writev",
        b"pidfd_getfd",
        b"open_by_handle_at",
        b"mount",
        b"setns",
        b"unshare",
        b"bpf",
    ):
        number = check(sec.seccomp_syscall_resolve_name(name))
        check(sec.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, number, 0))
    check(sec.seccomp_load(ctx))
    sec.seccomp_release(ctx)


if __name__ == "__main__":
    restrict(json.loads(sys.argv[1]), sys.argv[2])
    os.execv(sys.argv[3], sys.argv[3:])
