# Publishing this repository

The repository is prepared and verified: 22 files, <1 MB, no credentials in any
commit. Both patch series were verified to apply to fresh upstream clones:

* `patches/esp-miner/*.patch` — `git am` onto a fresh `bitaxeorg/ESP-Miner` at
  tag `v2.14.2` succeeds.
* `patches/esp-claw/*.patch` — `git apply` onto `espressif/esp-claw` at commit
  `50072775cfa20d7ce25a9b27591d9d7c8b9dbab5` succeeds.

Nothing is pushed yet: this machine has no GitHub credentials.

## 1. Authenticate (pick one)

**SSH** — add this key to GitHub (Settings → SSH and GPG keys):

```
ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOIEaHjQE8NWNgtmT0GSZZwC/kbt4HpjJZH/OjdtDZEk dmitrywat@gmail.com
```

verify with `ssh -T git@github.com`, then switch the remote to SSH:

```bash
git remote set-url origin git@github.com:AWintremuteAI/mimiclaw_miner.git
```

**gh CLI** — `sudo apt install gh && gh auth login`, then:

```bash
gh repo create AWintremuteAI/mimiclaw_miner --public \
   --description "esp-claw agent running beside Bitaxe ESP-Miner without losing hashrate" \
   --source . --remote origin --push
```

## 2. Create and push (without gh)

Create the empty repo in the GitHub UI (no README, no license), then:

```bash
cd ~/github/mimiclaw_miner
git remote add origin git@github.com:AWintremuteAI/mimiclaw_miner.git   # if not set
git branch -M main
git push -u origin main
```

Suggested topics: `bitaxe`, `esp-miner`, `esp-claw`, `esp32-s3`, `llm-agent`,
`firmware`.

## 3. Do NOT publish

`src/` (1.2 GB of upstream clones), `firmware/` binaries, `data/` captures and
`~/.copilot` session files are all ignored by `.gitignore`. Check before pushing:

```bash
git status --porcelain            # must be empty
git ls-files | wc -l              # expect 22
du -sh .git                       # expect ~1 MB
```

## 4. Secret hygiene

The device's Telegram bot token appeared in raw serial captures during
debugging. It was never committed (verified with `git grep` across all
commits), and docs show it only as `<bot-token>` / redacted. If you paste any
console log into an issue or the README, redact `bot<id>:<secret>`. Consider
rotating the token via @BotFather anyway, since it appeared in shell history on
this machine.
