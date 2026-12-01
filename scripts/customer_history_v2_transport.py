"""Materialize only the pinned CustomerService predecessor objects, without exposing bodies."""
from hashlib import sha1, sha256
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
from tempfile import mkdtemp

COMMIT = 'b12f18aa3c07f9839473f22b7eeb5a48221dd5f4'
PINS = {'Legacy.Maliev.CustomerService.Tests/Workflows/WorkflowContractTests.cs': ('83978feb2e84fa2e14c13861ae897791a7202fdd', 48164),
 '.github/workflows/_build-and-test.yml': ('450cbb8c7075b707463d5709d4e41dc289a5618b', 9493),
 '.github/workflows/customer-company-focused-proof.yml': ('4e58090d5c321a5dc245d858aead2d8bac36183e', 7598),
 '.github/workflows/customer-default-page-focused-proof.yml': ('083e94788a51f50b1dc8fa96588c6bef5037244c', 4894),
 '.github/workflows/customer-email-focused-proof.yml': ('076f0be2c63540dd51a93092e6e7fc30f151dab2', 3723),
 'docs/original-native-logging-source-cohort.json': ('cc439c10a043a752527c352b6bb2a6b1a54eebc0', 12064),
 'docs/original-native-logging-source-cohort.md': ('fc4b9918b61869cb0a1b2e8df172e50320c392bf', 801)}
ORIGIN = "https://github.com/MALIEV-Co-Ltd/Legacy.Maliev.CustomerService"
SLOT = ".ci-customer-history-v2"
VAR = "CUSTOMER_HISTORY_V2_REPO"
OID = re.compile(r"[0-9a-f]{40}")
CONFIG_KEYS = re.compile(
    r"core\.(repositoryformatversion|filemode|bare|logallrefupdates|ignorecase|precomposeunicode|"
    r"symlinks|sparsecheckout|sparsecheckoutcone)|extensions\.worktreeconfig|"
    r"gc\.auto|remote\.origin\.(url|fetch|promisor|partialclonefilter)"
)


def require(condition):
    if not condition:
        raise ValueError("Isolated Customer history validation failed")


def git(root, *args, data=None):
    env = {
        "PATH": os.defpath, "LC_ALL": "C", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
        "GIT_TERMINAL_PROMPT": "0", "GIT_ALLOW_PROTOCOL": "",
    }
    # PATH may prefer a runner-installed Git supporting the offline guards.
    env["PATH"] = os.environ.get("PATH", os.defpath)
    p = subprocess.run(
        ["git", "--no-replace-objects", "--no-lazy-fetch", "-C", str(root), *args],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, timeout=20, check=False
    )
    require(p.returncode == 0)
    return p.stdout


def regular(p):
    s = p.lstat()
    return stat.S_ISREG(s.st_mode) and s.st_nlink == 1 and s.st_uid == os.geteuid()


def config_ok(root, path):
    require(regular(path))
    data = git(root, "config", "--no-includes", "--null", "--file", str(path), "--list")
    entries = {}
    for field in data.rstrip(b"\0").split(b"\0") if data else ():
        raw, sep, value = field.partition(b"\n")
        key = raw.decode("ascii")
        require(sep and CONFIG_KEYS.fullmatch(key) and key not in entries)
        entries[key] = value
    if path.name == "config":
        require(entries.get("remote.origin.url") in {ORIGIN.encode(), (ORIGIN+".git").encode()})
        require(entries.get("core.bare") == b"false")
    else:
        require(set(entries) <= {"core.sparsecheckout", "core.sparsecheckoutcone"})


def isolate(workspace, temp, env_file, commit, pins):
    def dir_ok(p):
        return p.is_absolute() and p == p.resolve(strict=True) and p.is_dir() and p.stat().st_uid == os.geteuid()

    require(dir_ok(workspace) and dir_ok(temp) and not temp.is_relative_to(workspace) and
            not workspace.is_relative_to(temp))
    require(env_file.is_absolute() and env_file == env_file.resolve(strict=True) and
            env_file.is_relative_to(temp) and regular(env_file))
    require(OID.fullmatch(commit) and len(pins) == 7)
    source = workspace / SLOT
    git_dir = source / ".git"
    require(dir_ok(source) and dir_ok(git_dir))
    require(dir_ok(git_dir / "objects"))
    for path in git_dir.rglob("*"):
        m = path.lstat().st_mode
        require(stat.S_ISDIR(m) or regular(path))
    for name in ("commondir", "objects/info/alternates", "objects/info/http-alternates", "refs/replace"):
        require(not (git_dir / name).exists())
    config_ok(temp, git_dir / "config")
    if (git_dir / "config.worktree").exists():
        config_ok(temp, git_dir / "config.worktree")
    require(git(source, "rev-parse", "--show-toplevel").decode().strip() == str(source))
    require(git(source, "rev-parse", "--absolute-git-dir").decode().strip() == str(git_dir))
    require(git(source, "rev-parse", "HEAD^{commit}").decode().strip() == commit)
    require((git_dir / "shallow").read_text(encoding="ascii").splitlines() == [commit])

    files = {}
    pending = [source]
    while pending:
        for p in pending.pop().iterdir():
            if p == git_dir:
                continue
            if stat.S_ISDIR(p.lstat().st_mode):
                pending.append(p)
            else:
                require(regular(p))
                files[p.relative_to(source).as_posix()] = p
    require(files.keys() == pins.keys())
    refs = {commit: ("commit", None)}

    def lookup(expr):
        oid = git(source, "rev-parse", "--verify", expr).decode().strip()
        require(OID.fullmatch(oid))
        return oid

    refs[lookup(commit + "^{tree}")] = ("tree", None)
    for name, (oid, size) in pins.items():
        p = files[name]
        require(OID.fullmatch(oid) and 0 < size <= 1_000_000 and p.stat().st_size == size)
        require(sha1(b"blob " + str(size).encode() + b"\0" + p.read_bytes()).hexdigest() == oid)
        require(lookup(commit + ":" + name) == oid)
        refs[oid] = ("blob", size)
        for parent in Path(name).parents:
            if parent != Path("."):
                refs[lookup(commit + ":" + parent.as_posix())] = ("tree", None)

    dest = Path(mkdtemp(prefix="customer-history-v2-", dir=temp))
    try:
        require(not any(c in str(dest) for c in ("\n", "\r", "\x00")))
        git(dest, "init", "--bare", "--quiet", "--object-format=sha1", "--template=")
        for oid, (kind, size) in refs.items():
            reported = int(git(source, "cat-file", "-s", oid).strip())
            require(0 < reported <= 1_000_000 and (size is None or reported == size))
            body = git(source, "cat-file", kind, oid)
            require(len(body) == reported)
            written = git(dest, "hash-object", "-w", "-t", kind, "--stdin", data=body).decode().strip()
            require(written == oid)
        (dest / "HEAD").write_text(commit + "\n", encoding="ascii")
        (dest / "shallow").write_text(commit + "\n", encoding="ascii")
        require(git(dest, "rev-parse", "--is-bare-repository") == b"true\n")
        for name, (oid, size) in pins.items():
            require(git(dest, "rev-parse", "--verify", commit + ":" + name).strip() == oid.encode())
            require(int(git(dest, "cat-file", "-s", oid)) == size)

        # Remove the disposable checkout only after the offline copy is proven usable.
        shutil.rmtree(source)
        fd = os.open(env_file, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW)
        with os.fdopen(fd, "a", encoding="utf-8") as f:
            require(stat.S_ISREG(os.fstat(f.fileno()).st_mode))
            f.write(f"{VAR}={dest}\n")
    except BaseException:
        shutil.rmtree(dest)
        raise
    return dest


# SHA-256 values are the immutable predecessor profile pins, independent of Git SHA-1.
PREDECESSOR_DIGESTS = {
    'Legacy.Maliev.CustomerService.Tests/Workflows/WorkflowContractTests.cs': '74e6af5b741a4c29b0cfd502fbbf9c2459a0038a2ac8aa96ed7912fbf6d53061',
    ".github/workflows/_build-and-test.yml": "8a7f6a3521c81507d7a72c051e678a2194c3721ec619a4e8b90e907ddd670f3b",
    ".github/workflows/customer-company-focused-proof.yml": "917175f1960b535a471d5aa835cb95580760c492ebbf2104d178c77b39bd140b",
    ".github/workflows/customer-default-page-focused-proof.yml": "6b7014bfe87165e4a941a295d64ccd836ccec1e4d4ec43d5e1d54af493e55ea5",
    ".github/workflows/customer-email-focused-proof.yml": "d90b9062c93f129bf7710391ea3225d2dcbe9c506671608296234f01a9eafb8d",
    "docs/original-native-logging-source-cohort.json": "7ed08fa93fcfdb5df571d250c26cd4c35a8ccddb7702c0cfa4a6b0e1fde99b81",
    "docs/original-native-logging-source-cohort.md": "30497becc0fa95d788cdbeb036016e4c71ce63285fd20f90cc94df0f17e0de5f",
}


def verified_predecessor(repo, runner_temp, path, commit, pins, digests):
    # Closed caller scope. Neither arbitrary revisions nor arbitrary paths reach Git.
    require(path in pins and path in digests and OID.fullmatch(commit))
    require(runner_temp.is_absolute() and runner_temp == runner_temp.resolve(strict=True)
            and runner_temp.is_dir())
    require(repo.is_absolute() and repo.parent == runner_temp and repo == repo.resolve(strict=True)
            and re.fullmatch(r"customer-history-v2-[a-z0-9_]+", repo.name))
    state = repo.stat()
    require(stat.S_ISDIR(state.st_mode) and state.st_uid == os.geteuid() and
            stat.S_IMODE(state.st_mode) == 0o700)
    require(regular(repo / "config") and regular(repo / "HEAD") and regular(repo / "shallow"))
    require((repo / "HEAD").read_bytes() == (commit + "\n").encode() ==
            (repo / "shallow").read_bytes())
    for entry in ("commondir", "config.worktree", "objects/info/alternates", "objects/info/http-alternates", "refs/replace"):
        q = repo / entry
        require(not q.exists() and not q.is_symlink())
    for entry in ("objects", "objects/info", "objects/pack"):
        q = repo / entry
        require(q.is_dir() and q == q.resolve(strict=True))
    cfg = git(runner_temp, "config", "--no-includes", "--null", "--file", str(repo / "config"), "--list")
    require(sorted(cfg.rstrip(b"\0").split(b"\0")) == [
        b"core.bare\ntrue", b"core.filemode\ntrue", b"core.repositoryformatversion\n0",
    ])
    oid, size = pins[path]
    require(OID.fullmatch(oid) and 0 < size <= 1_000_000)
    require(git(repo, "rev-parse", "--verify", commit + ":" + path).strip() == oid.encode())
    require(int(git(repo, "cat-file", "-s", oid)) == size)
    data = git(repo, "cat-file", "blob", oid)
    require(len(data) == size and sha256(data).hexdigest() == digests[path] and
            sha1(b"blob " + str(size).encode() + b"\0" + data).hexdigest() == oid)
    return data


def read_predecessor(path):
    try:
        return verified_predecessor(Path(os.environ[VAR]), Path(os.environ["RUNNER_TEMP"]),
                                    path, COMMIT, PINS, PREDECESSOR_DIGESTS)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, UnicodeError):
        raise ValueError("Exact pinned Customer predecessor is unavailable") from None


if __name__ == "__main__":
    try:
        isolate(*(Path(os.environ[k]) for k in ("GITHUB_WORKSPACE", "RUNNER_TEMP", "GITHUB_ENV")), COMMIT, PINS)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, UnicodeError):
        raise SystemExit("Could not verify and isolate the pinned Customer history.")
