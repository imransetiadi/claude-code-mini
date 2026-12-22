# ---------- dangerous commands, part 2: cloud, clusters and databases, and a project's own list ----------
# Same idea as 59_guard.py: only what destroys something that is hard to get back. Deleting a pod or a single object is
# everyday work and isn't asked about; deleting a namespace, a bucket, a database or all infrastructure is.
_VALUE_OPTIONS = {  # options whose next word is their value, so that word isn't mistaken for the action
    "-n", "--namespace", "--context", "--kubeconfig", "--cluster", "--user", "-s", "--server", "--kube-context", "--profile",
    "--region", "-o", "--output", "--endpoint-url", "--query", "--project", "--account", "--subscription",
    "--resource-group", "-g", "--zone", "-R", "--repo", "-H", "--host", "--hostname", "--log-level", "-l", "--selector",
    "-C", "--cwd", "-f", "--file", "--filename", "-p", "--project-name", "--env-file", "--stack", "--app", "-u", "--db",
    "--schema", "--config", "--port", "--password", "--terragrunt-working-dir", "--working-dir", "-X", "--method"}
_RUNNERS = {"npx": 0, "bunx": 0, "pnpx": 0, "pnpm": 1, "yarn": 1, "bundle": 1, "poetry": 1, "uv": 1, "uvx": 0, "pipenv": 1,
            "composer": 1}  # program -> 1: "exec", "dlx" or "run" may follow it
_CREDENTIAL_RUNNERS = {"aws-vault", "doppler", "dotenv", "op", "infisical", "chamber", "envchain"}  # … -- command
_K8S_KINDS = re.compile(r"(?:ns|namespaces?|pv|pvc|persistentvolume(?:claim)?s?|crds?|customresourcedefinitions?(?:\..*)?|sts|"
                        r"statefulsets?(?:\..*)?|secrets?|nodes?|no|all)", re.I)
_AWS_HARMLESS = {"delete-tags", "delete-message", "delete-message-batch", "delete-object-tagging", "delete-item",
                 "delete-object", "delete-metric-filter"}
_DELETES = {"delete", "destroy", "rm", "remove", "del"}
_HOSTS = {"doctl", "heroku", "fly", "flyctl", "vercel", "netlify", "firebase", "wrangler", "supabase", "railway", "linode-cli",
          "hcloud", "scw", "ibmcloud", "oci", "eksctl", "kops", "vagrant", "planetscale", "pscale", "neonctl", "neon", "turso"}


class OwnRule(str):
    """A reason that comes from the project's own list, not from knowing that the command destroys something."""


def _positional(args: list[str]) -> list[str]:
    out, skip = [], False
    for a in args:
        if skip and not a.startswith("-"):
            skip = False
            continue
        skip = a in _VALUE_OPTIONS
        if not a.startswith("-"):
            out.append(a)
    return out


def _unwrap_runner(name: str, args: list[str]) -> tuple[str, list[str]]:
    """npx prisma …, bundle exec rails …, aws-vault exec prod -- terraform …: the program that really runs."""
    for _ in range(3):
        if name in _CREDENTIAL_RUNNERS and "--" in args:
            rest = args[args.index("--") + 1:]
        elif name in _RUNNERS:
            rest = args
            while rest and rest[0].startswith("-"):
                rest = rest[1:]
            if _RUNNERS[name] and rest and rest[0] in ("exec", "dlx", "run", "x"):
                rest = rest[1:]
            while rest and rest[0].startswith("-"):
                rest = rest[1:]
        else:
            break
        if not rest:
            break
        name, args = os.path.basename(rest[0]).lower(), rest[1:]
    if re.fullmatch(r"python[\d.]*|php|ruby|node", name) and args and re.search(r"manage\.py$|artisan$|/(?:rails|rake)$", args[0]):
        name, args = os.path.basename(args[0]).lower(), args[1:]
    return name.removesuffix(".exe").removesuffix(".cmd"), args


def _cloud_reason(name: str, args: list[str]) -> str:
    """Why this program with these arguments destroys something in a cloud, a cluster or a database, or ""."""
    name, args = _unwrap_runner(name, args)
    host = name in ("redis-cli", "valkey-cli", "dropdb", "mysqladmin", "mongo", "mongosh")  # there -h is the server
    if any(re.fullmatch(r"--dry-?run(?:=.*)?|--help|-h|--what-if|-WhatIf", a) and a not in ("--dry-run=none", "--dry-run=false")
           and not (host and a == "-h") for a in args):
        return ""
    pos = _positional(args)
    verb, rest = (pos[0].lower() if pos else ""), [p.lower() for p in pos[1:]]
    flags = {a.split("=", 1)[0] for a in args if a.startswith("-")}
    short = "".join(a[1:] for a in args if re.fullmatch(r"-[A-Za-z]+", a))
    infra = T("destroys the infrastructure it manages", "menghancurkan infrastruktur yang dikelolanya")
    data = T("deletes a database or its contents", "menghapus database atau isinya")
    volumes = T("deletes Docker volumes and the data in them", "menghapus volume Docker beserta datanya")

    def cloud(what: str) -> str:
        return T(f"deletes something in the cloud ({what})", f"menghapus sesuatu di cloud ({what})")

    if name in ("terraform", "tofu", "terragrunt"):
        if verb == "destroy" or (verb in ("run-all", "run") and "destroy" in rest) \
                or (verb == "apply" and flags & {"-destroy", "--destroy"}):
            return infra
        if (verb, *rest[:1]) in (("state", "rm"), ("workspace", "delete")):
            return T("makes Terraform forget what it manages", "membuat Terraform lupa apa yang dikelolanya")
    elif name in ("pulumi", "cdk", "cdktf", "sam", "sls", "serverless", "copilot"):
        if verb in ("destroy", "delete", "remove") or (name == "pulumi" and verb == "stack" and "rm" in rest):
            return infra
    elif name in ("kubectl", "oc", "k", "kubecolor") and verb == "delete":
        kinds = [k for r in rest[:1] for k in r.split("/")[0].split(",")] + [r.split("/")[0] for r in rest if "/" in r]
        if any(_K8S_KINDS.fullmatch(k) for k in kinds) or "--all" in flags:
            return T("deletes a whole part of the cluster", "menghapus satu bagian utuh dari cluster")
    elif name == "helm" and verb in ("uninstall", "delete", "del", "un"):
        return T("removes a release from the cluster", "menghapus sebuah release dari cluster")
    elif name in ("gh", "glab"):
        method = " ".join(args).upper()
        if (rest[:1] == ["delete"] and verb in ("repo", "release", "issue", "secret", "project", "org")) \
                or (verb == "api" and re.search(r"(?:-X|--METHOD)[ =]?DELETE\b", method)):
            where = "GitHub" if name == "gh" else "GitLab"
            return T(f"deletes something on {where}", f"menghapus sesuatu di {where}")
    elif name == "aws":
        action = rest[0] if rest else ""
        if verb == "s3" and ((action == "rm" and "--recursive" in flags) or (action == "rb" and "--force" in flags)):
            return T("deletes everything in an S3 bucket or folder", "menghapus semua isi bucket atau folder S3")
        if re.match(r"(?:delete|terminate|purge|deregister)-", action) and action not in _AWS_HARMLESS:
            return cloud(f"aws {verb} {action}")
    elif name in ("gcloud", "az"):
        if any(w in ("delete", "purge", "delete-batch") for w in rest) or (name == "gcloud" and verb == "storage" and "rm" in rest and ("r" in short.lower() or "--recursive" in flags)):
            return cloud(" ".join([name, *pos[:4]]))
    elif name == "gsutil" and ((verb == "rm" and "r" in short.lower()) or verb == "rb" or (verb == "-m" and "rm" in rest)):
        return cloud("gsutil " + verb)
    elif name == "bq" and verb == "rm":
        return data
    elif name in _HOSTS:
        words = [w for p in [verb, *rest] for w in p.split(":")]
        if any(w in _DELETES for w in words) or (name == "heroku" and "reset" in words):
            return cloud(" ".join([name, *pos[:3]]))
        if name == "supabase" and "reset" in words and "--linked" in flags:
            return data
    elif name.startswith("remove-az") or re.match(r"remove-(?:s3bucket|rdsdbinstance|cfnstack|ec2instance)", name):
        return cloud(name)
    elif name in ("docker", "podman", "nerdctl", "docker-compose", "podman-compose"):
        if name.endswith("-compose") or verb == "compose":
            if "down" in [verb, *rest] and ("--volumes" in flags or "v" in short):
                return volumes
        elif (verb == "volume" and rest[:1] and rest[0] in ("rm", "remove", "prune")) \
                or (verb == "system" and "prune" in rest and "--volumes" in flags):
            return volumes
    elif name in ("dropdb", "mongo", "mongosh"):
        if name == "dropdb" or re.search(r"dropDatabase\s*\(|\.drop\s*\(|deleteMany\s*\(\s*\{\s*\}\s*\)", " ".join(args)):
            return data
    elif (name == "mysqladmin" and "drop" in [verb, *rest]) or (name in ("redis-cli", "valkey-cli") and {verb, *rest} & {"flushall", "flushdb"}):
        return data
    elif name == "prisma" and ((verb == "migrate" and "reset" in rest) or (verb == "db" and "--force-reset" in flags)):
        return data
    elif name in ("rails", "rake", "sequelize", "sequelize-cli", "artisan", "manage.py"):
        if verb in ("db:drop", "db:drop:all", "db:reset", "db:migrate:reset", "db:wipe", "migrate:fresh", "migrate:reset", "flush", "reset_db"):
            return data
    elif name in ("npm", "pnpm") and verb == "unpublish":
        return T("takes a published package offline", "menarik paket yang sudah dipublikasikan")
    elif name == "crontab" and "r" in short:
        return T("deletes all your scheduled jobs (cron)", "menghapus semua jadwal cron-mu")
    return ""


def guard_rules(repo: Path) -> tuple[list[tuple[str, str]], str]:
    """The project's own list from "guard" in .claude-code-mini.json: [(command, reason or "")], and a warning when the
    file is there but can't be used. The list only adds commands to ask about; it can't switch anything off."""
    data, fname = project_config(repo)
    if not data:
        for f in (repo / name for name in ACTION_FILES):
            if f.is_file():
                try:
                    if not isinstance(json.loads(f.read_text(encoding="utf-8-sig")), dict):
                        raise ValueError("not an object")
                except (OSError, ValueError):
                    return [], T(f"{f.name} can't be read, so this project's own guard list is not used.",
                                 f"{f.name} tidak bisa dibaca, jadi daftar penjaga milik proyek ini tidak dipakai.")
        return [], ""
    raw = data.get("guard")
    if raw is None:
        return [], ""
    rules = []
    for x in raw if isinstance(raw, list) else [None]:
        cmd, why = (x.get("command"), x.get("why")) if isinstance(x, dict) else (x, "")
        if not isinstance(cmd, str) or not cmd.strip() or not isinstance(why or "", str):
            return rules, T(f'"guard" in {fname} must be a list of commands, e.g. ["./deploy.sh prod", "npm run release*"].',
                            f'"guard" di {fname} harus berupa daftar command, mis. ["./deploy.sh prod", "npm run release*"].')
        rules.append((oneline(cmd), oneline(why or "")))
    return rules[:200], ""


def _own_reason(raw: str, words: list[str], own: list[tuple[str, str]]) -> str:
    """The first rule of the project's own list this command starts with (* = anything)."""
    if not own:
        return ""
    text = " ".join(words)
    for cmd, why in own:
        rx = ".*".join(re.escape(p) for p in cmd.split("*")) + ("" if cmd.endswith("*") else r"(?=\s|$)")
        if re.match(rx, text) or re.match(rx, oneline(raw)):
            return OwnRule(why or T(f'is on this project\'s own guard list ("{cmd}")', f'ada di daftar penjaga milik proyek ini ("{cmd}")'))
    return ""
