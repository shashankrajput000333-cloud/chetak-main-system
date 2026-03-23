# Chetak VPS Server — Operations Record

> **Purpose**: Single source of truth for ALL server state. Every agent MUST read this before making ANY server change and update it after.
>
> **Rule**: If you SSH into the server, you MUST update this file.

## Connection

| Field | Value |
|-------|-------|
| IP | 160.250.205.59 |
| SSH Port | 22 |
| OS | AlmaLinux 9.5 (RHEL-based) |
| Kernel | 5.14.0-503.16.1.el9_5.x86_64 |
| Provider | VPS (QEMU/KVM) |
| Hostname | shashankrajput000333 |

### SSH Access (Copy-Paste for Agents)

**Key-based auth (PREFERRED)** — keys stored locally, gitignored:

```python
import paramiko
key = paramiko.Ed25519Key.from_private_key_file("infrastructure/vps/keys/chetak_deploy_root")
client = paramiko.SSHClient()
client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
client.connect("160.250.205.59", port=22, username="root", pkey=key, timeout=15)
stdin, stdout, stderr = client.exec_command("your-command-here")
print(stdout.read().decode())
client.close()
```

**For chetak (deploy) user** — use for Docker operations:
```python
key = paramiko.Ed25519Key.from_private_key_file("infrastructure/vps/keys/chetak_deploy_user")
client.connect("160.250.205.59", port=22, username="chetak", pkey=key, timeout=15)
```

**Password auth (fallback)** — root password: `Z2Fd9qFDuk@wjKv9`
```python
client.connect("160.250.205.59", port=22, username="root", password="Z2Fd9qFDuk@wjKv9", timeout=15)
```

### Key Files (Local)

| File | User | Location on Server |
|------|------|--------------------|
| `infrastructure/vps/keys/chetak_deploy_root` | root | `/root/.ssh/chetak_deploy` |
| `infrastructure/vps/keys/chetak_deploy_user` | chetak | `/home/chetak/.ssh/chetak_deploy` |

> **IMPORTANT**: Keys are in `.gitignore` — they exist ONLY on the local machine. If lost, regenerate on the server.

## Hardware

| Resource | Spec |
|----------|------|
| CPU | 8 cores |
| RAM | 32 GB |
| Disk | 400 GB SSD (/dev/sda1, ext4) |
| Swap | 4.5 GB (512MB original + 4GB added) |

## Users

| User | Purpose | Groups | Shell |
|------|---------|--------|-------|
| root | System admin | root | /bin/bash |
| chetak | Deployment user | chetak, docker | /bin/bash |

## Installed Software

| Software | Version | Installed By | Date |
|----------|---------|-------------|------|
| Docker CE | 29.3.0 | Session 2026-03-16 | 2026-03-16 |
| Docker Compose | v5.1.0 (plugin) | Session 2026-03-16 | 2026-03-16 |
| Python 3.12 | 3.12.12 | Session 2026-03-16 | 2026-03-16 |
| Python 3.9 | 3.9.21 | Pre-installed (OS) | — |
| Git | 2.47.3 | Pre-installed (OS) | — |
| fail2ban | Latest | Session 2026-03-16 | 2026-03-16 |
| firewalld | Latest | Session 2026-03-16 | 2026-03-16 |
| Monit | 5.33.0 | Session 2026-03-18 | 2026-03-18 |

## Pre-Existing Software (CWP Panel)

> Do NOT remove these. CWP was pre-installed by the provider.

| Software | Version | Service | Ports |
|----------|---------|---------|-------|
| CWP (CentOS Web Panel) | Latest | cwpsrv | 2030, 2031, 2082-2096, 2302 |
| Apache httpd | 2.4.x | httpd | 80, 443 |
| MariaDB | 10.5 | mariadb | 3306 (localhost only) |
| Dovecot | Latest | dovecot | 143, 993, 4190 |
| Postfix | Latest | postfix | 25, 465, 587 |
| Pure-FTPd | Latest | pure-ftpd | 21 |
| BIND (named) | Latest | named | 53 (localhost only) |
| PHP-FPM | Multiple | cwp-phpfpm, cwpsrv-phpfpm | — |

## Firewall (CSF — ConfigServer Firewall)

> **IMPORTANT**: CSF is the SOLE firewall. firewalld is DISABLED (CSF and firewalld conflict).
> Edit `/etc/csf/csf.conf` for port changes, then run `csf -r` to reload.
> DO NOT enable firewalld — it will break CSF.

**Config file**: `/etc/csf/csf.conf`
**Backups**: `/etc/csf/csf.conf.bak.20260316`, `/etc/csf/csf.conf.bak.20260318`, `/etc/csf/csf.conf.bak.20260318b`
**Alert email**: `LF_ALERT_TO = "shashankrajput000333@gmail.com"`

**TCP_IN (public inbound — NO Chetak ports)**:
```
20,21,22,25,53,80,110,143,443,465,853,587,993,995,
2030,2031,2082,2083,2086,2087,2095,2096
```

**Chetak ports (IP-restricted via csfpre.sh)**:
```
3000,3001,8000,8001,8002,8003,9090
```

| Port | Service | Access |
|------|---------|--------|
| 22 | SSH | Public (fail2ban protected) |
| 80, 443 | Apache/CWP | Public |
| 2030-2096 | CWP panels | Public |
| **3000** | **Chetak visor** | **IP-restricted** |
| **3001** | **Chetak mirror** | **IP-restricted** |
| **8000** | **Chetak forge** | **IP-restricted** |
| **8001** | **Chetak scout** | **IP-restricted** |
| **8002** | **Chetak brain** | **IP-restricted** |
| **8003** | **Chetak arena** | **IP-restricted** |
| **9090** | **Chetak watchtower** | **IP-restricted** |

**Chetak port access control** (`/usr/local/csf/bin/csfpre.sh`):
- ACCEPT from `103.211.52.20` (admin home ISP IP)
- ACCEPT from `172.16.0.0/12` (Docker internal)
- ACCEPT from `127.0.0.1` (localhost)
- DROP all others

> **How it works**: Chetak ports are NOT in CSF's TCP_IN (so CSF blocks them for everyone). `csfpre.sh` runs before CSF and adds iptables ACCEPT rules only for your IP. Default INPUT policy is DROP, so everyone else is blocked.

**IMPORTANT**: `csf -r` flushes iptables → breaks Docker NAT chains. `csfpost.sh` auto-restarts Docker to fix this. Never run `csf -r` without expecting a ~90s Docker restart.

### Updating Your IP (when ISP changes your IP)

Your home ISP assigns a dynamic public IP. If it changes (router restart, ISP rotation), you lose access to Chetak ports (3000-9090). SSH (port 22) always works.

**Server-side script**: `/usr/local/bin/update-chetak-ip`
- Auto-detects your current IP from the SSH connection (`$SSH_CLIENT`)
- Compares to saved IP in `/var/lib/chetak-allowed-ip`
- If unchanged: exits instantly (no restart, no downtime)
- If changed: updates `csfpre.sh` + `csf.allow`, restarts CSF + Docker (~90s)

**Local scripts** (in repo `scripts/` directory):
- `sync-server-ip.ps1` — SSHes to server, runs `update-chetak-ip`
- `setup-ip-sync-task.ps1` — Creates a Windows Scheduled Task to run it automatically

#### Option A: Manual (run when needed)

When you notice you can't access Chetak ports:

```powershell
# From repo root — SSHes in and updates your IP
powershell -ExecutionPolicy Bypass -File scripts\sync-server-ip.ps1

# Or SSH manually and run:
ssh -i infrastructure\vps\keys\chetak_deploy_root root@160.250.205.59
update-chetak-ip
# Output: "IP changed: OLD -> NEW" or "IP unchanged"
```

Check log:
```powershell
Get-Content $env:TEMP\chetak-ip-sync.log -Tail 10
```

#### Option B: Automated (every 30 min)

Enable the Windows Scheduled Task:

```powershell
# Setup (run once in admin PowerShell from repo root):
powershell -ExecutionPolicy Bypass -File scripts\setup-ip-sync-task.ps1

# Verify:
Get-ScheduledTask -TaskName ChetakIPSync

# Test immediately:
Start-ScheduledTask -TaskName ChetakIPSync

# Check log:
Get-Content $env:TEMP\chetak-ip-sync.log -Tail 10

# Disable/remove:
Unregister-ScheduledTask -TaskName ChetakIPSync
```

When automated: every 30 min your PC SSHes to the server. If IP hasn't changed (99% of runs), it exits instantly with no disruption. If IP changed, ~90s Docker restart.

> **Current status**: Automated task is **DISABLED**. Use Option A (manual) or re-enable with `setup-ip-sync-task.ps1`.

## SSH Configuration (/etc/ssh/sshd_config)

| Setting | Value | Purpose |
|---------|-------|---------|
| MaxAuthTries | 3 | Limit brute-force attempts |
| LoginGraceTime | 30 | 30s to authenticate |
| ClientAliveInterval | 300 | 5min keepalive |
| ClientAliveCountMax | 2 | Drop after 2 missed keepalives |
| X11Forwarding | no | Disable X11 (attack surface) |
| PermitRootLogin | yes (default) | TODO: switch to key-only |
| PasswordAuthentication | yes (default) | TODO: switch to key-only after adding SSH keys |

**Backup**: `/etc/ssh/sshd_config.bak` (pre-hardening copy)

## Monit Configuration

**Config file**: `/etc/monitrc` (mode 0700)
**Log**: `/var/log/monit.log`
**Web interface**: localhost:2812 only (not exposed)

| Target | Type | Action |
|--------|------|--------|
| httpd | Process (pidfile) | Auto-restart on HTTP fail; alert after 3 restarts in 5 cycles |
| cwpsrv | Process (matching) | Auto-restart; alert after 3 restarts in 5 cycles |
| cwp-phpfpm | Process (matching) | Auto-restart; alert after 3 restarts in 5 cycles |
| localhost | System | Alert on: load >2/core (10 cycles), memory >90%, swap >50%, CPU >90% (5 cycles) |
| rootfs | Filesystem | Alert on disk >85% |

**Alert email**: `shashankrajput000333@gmail.com`

## fail2ban Configuration

| Jail | Enabled | MaxRetry | BanTime | FindTime |
|------|---------|----------|---------|----------|
| sshd | yes | 5 | 3600s (1hr) | 600s (10min) |

Config file: `/etc/fail2ban/jail.local`

## Docker Configuration

| Setting | Value |
|---------|-------|
| Storage driver | overlay2 |
| Log driver | json-file (10MB max, 3 files) |
| DNS | 8.8.8.8, 8.8.4.4, 1.1.1.1 |
| Config file | /etc/docker/daemon.json |

### Docker DNS vs BIND (named) Conflict — CRITICAL

**Problem (discovered 2026-03-23)**: CWP's BIND (`named`) listens on `any` interface (including Docker bridge gateway IPs: `172.17.0.1`, `172.18.0.1`, etc.) with `recursion no`. Docker's embedded resolver (`127.0.0.11`) forwards to these gateway IPs where BIND intercepts but can't resolve external domains → all container DNS fails → broker APIs unreachable → no ticks → no signals.

**Symptoms**: `socket.gaierror: [Errno -3] Temporary failure in name resolution` inside any container trying to reach external hosts (`api-t2.fyers.in`, `api.upstox.com`, etc.).

**Fix**: Restart Docker daemon (`systemctl restart docker`). This re-creates the embedded resolver chains so they properly use the `dns` entries from `/etc/docker/daemon.json` (8.8.8.8, 8.8.4.4, 1.1.1.1) instead of falling through to BIND on the gateway IP.

**IMPORTANT**: This can recur after:
- `csf -r` (CSF reload flushes iptables, `csfpost.sh` restarts Docker, but DNS state may be stale)
- `systemctl restart named` (BIND rebinds to new Docker bridge IPs)
- Server reboot (boot order: named → Docker — usually OK, but verify)

**Verification command**:
```bash
docker exec chetak-scout python3 -c "import socket; print(socket.getaddrinfo('api-t2.fyers.in', 443)[0][4])"
# Expected: ('104.18.x.x', 443)
# If fails: systemctl restart docker && cd /opt/chetak && docker compose -f infrastructure/docker/docker-compose.yml up -d
```

**Root cause NOT fixed** (BIND `listen-on { any; }` is CWP-managed — changing it risks breaking CWP). The fix is operational: restart Docker when DNS breaks. Long-term: either restrict BIND to `listen-on { 127.0.0.1; 160.250.205.59; }` (excludes Docker bridges) or switch to a DNS forwarder like `dnsmasq`.

## System Tuning

**Config file**: `/etc/sysctl.d/99-chetak.conf`

| Parameter | Value | Why |
|-----------|-------|-----|
| vm.swappiness | 10 | Prefer RAM over swap |
| net.ipv4.tcp_keepalive_time | 600 | Faster dead connection cleanup |
| net.core.somaxconn | 65535 | High connection backlog for Kafka/Redis |
| fs.inotify.max_user_watches | 524288 | Docker container file watches |
| fs.file-max | 2097152 | Max open files system-wide |
| net.ipv4.ip_local_port_range | 1024 65535 | More ephemeral ports for Docker |
| net.ipv4.tcp_tw_reuse | 1 | Reuse TIME_WAIT sockets |
| net.ipv4.tcp_fin_timeout | 15 | Faster socket cleanup |
| vm.max_map_count | 262144 | Required by Kafka/Elasticsearch |

**Transparent Hugepages**: `never` (persisted in `/etc/rc.local`). THP causes Redis latency spikes.

**File descriptor limits**: `/etc/security/limits.d/99-chetak.conf` — 65536 soft/hard for all users.

**Swap**:
| File | Size | Source |
|------|------|--------|
| /swapfile | 512MB | Original (provider) |
| /swapfile2 | 4GB | Added 2026-03-16 |

## Directory Structure

| Path | Owner | Purpose |
|------|-------|---------|
| /opt/chetak | chetak:chetak | Deployment directory (Chetak platform) |
| /root | root | System admin home |
| /home/chetak | chetak | Deploy user home |

## SELinux

**Status**: Disabled (CWP default)

---

## Change Log

| Date | Agent/Session | Changes Made |
|------|--------------|-------------|
| 2026-03-16 | Claude session (Day 1 readiness) | Initial audit, firewalld install+config, fail2ban install+config, SSH hardening (MaxAuthTries 3, LoginGraceTime 30, X11 off), swap 4GB added, Docker 29.3+Compose v5.1 installed, Python 3.12 installed, chetak user created with docker group, /opt/chetak created, Docker daemon config (overlay2, log rotation), SSH ed25519 key pairs generated for root+chetak, key-based auth verified |
| 2026-03-16 | Claude session (continued) | Discovered CSF (CWP firewall) conflicts with firewalld. Disabled firewalld, CSF is now sole firewall. Added Chetak ports (3000,3001,8000-8003,9090) to CSF TCP_IN/TCP_OUT. Backup: `/etc/csf/csf.conf.bak.20260316` |
| 2026-03-16 | Claude session (server tuning) | Fixed CSF/LFD service start (iptables path issue after Docker install). Disabled THP (Redis latency). Kernel tuning: somaxconn 65535, max_map_count 262144, file-max 2M, tcp_keepalive 600s, port range expanded. Ulimits: nofile 65536. Security updates running in background (`/var/log/chetak-security-update.log`). |
| 2026-03-16 | Claude session (first deploy) | Fixed Docker DNS (added 8.8.8.8/8.8.4.4/1.1.1.1 to daemon.json). Cloned repo via SSH deploy key. Built 7/8 images (visor failed — TS build error). Started 13/14 containers (all healthy). Bootstrap: 19 strategies, 202 instruments, admin user created. API accessible at http://160.250.205.59:8000. Engine running in paper mode. |
| 2026-03-18 | Claude session (CWP security) | **CWP security audit fixes**: (1) Ghost files cleared — restarted `cwp-phpfpm` + `cwpsrv-phpfpm` (stale .so libs from prior yum update). (2) Applied all yum updates (~119 packages: rpm, tzdata, openldap, python3-dnf, qemu-guest-agent, etc.). (3) Enabled `hidepid=2` on `/proc` — non-root users can only see own processes. Added to `/etc/fstab` for persistence. Backup: `/etc/fstab.bak.20260318`. (4) Set CSF/LFD alert email to `shashankrajput000333@gmail.com`. Backup: `/etc/csf/csf.conf.bak.20260318`. (5) Installed Monit 5.33.0 (EPEL) — monitors httpd, cwpsrv, cwp-phpfpm, system resources, disk. Config: `/etc/monitrc`. **Remaining**: kernel reboot needed (running `5.14.0-503.16.1`, installed `5.14.0-611.38.1` security kernel). 2 CWP false positives remain (gconv-modules.cache + php-fpm port — both benign). 14/14 Docker containers healthy after all changes. |

---

## TODO (Future Sessions)

| Priority | Task | Notes |
|----------|------|-------|
| HIGH | SSH key-only auth | Add user's SSH public key, then disable PasswordAuthentication |
| HIGH | CI/CD pipeline | GitHub Actions + Docker Registry + deploy workflow |
| HIGH | Clone + deploy Chetak | git clone to /opt/chetak, docker compose up |
| HIGH | SSL/TLS certificates | Let's Encrypt via certbot for Chetak endpoints |
| MEDIUM | Nginx reverse proxy | Route 80/443 to Chetak services (visor, forge, grafana) |
| MEDIUM | Auto security updates | dnf-automatic for unattended patching |
| MEDIUM | Log rotation | Verify CWP + Chetak logs don't fill disk |
| MEDIUM | Monitoring | Server metrics (node_exporter) into Chetak Prometheus |
| LOW | CWP ports 2082-2096 | Open in firewall only if webmail/user panel needed |
| LOW | SMTP ports | Open only if sending mail from server |

---

## Agent Workflow for Server Changes

### Before ANY server change:
1. Read this file (`infrastructure/vps/SERVER.md`)
2. Read the Change Log — understand what was done before
3. Check the TODO list — maybe your task is already planned

### Making changes:
4. Use paramiko SSH (password in this file's Connection section)
5. Test changes in a reversible way when possible
6. Keep backups of config files before modifying (`.bak` suffix)

### After changes:
7. Update the relevant section of this file
8. Add a row to the Change Log
9. If you created new TODOs, add them to the TODO table
10. Commit this file with a descriptive message
