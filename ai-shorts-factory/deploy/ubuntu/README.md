# Ubuntu VPS — 24/7 AI Shorts Factory + ngrok

**This deployment is for Ubuntu only** (22.04 LTS or 24.04 LTS).

Windows/local dev: use `uvicorn` on your PC.  
Production 24/7: use an **Ubuntu VPS**.

---

## Connect from Windows (this VPS)

Your Oracle Cloud Ubuntu server:

| | |
|---|---|
| **Host** | `92.4.86.71` |
| **User** | `ubuntu` |
| **Key** | `D:\oracle vm\ssh-key-2026-06-19.key` |

**SSH login (double-click or terminal):**
```bat
ssh-connect.bat
```

Or manually:
```powershell
ssh -i "D:\oracle vm\ssh-key-2026-06-19.key" ubuntu@92.4.86.71
```

**Upload project + install on VPS (from Windows):**
```bat
deploy-to-vps.bat
```

Settings are in `deploy/ubuntu/vps.env` (not committed to git).

---

## 1. Create Ubuntu VPS

- Ubuntu **22.04** or **24.04**
- 2 GB+ RAM (FFmpeg video build)
- OpenSSH enabled

---

## 2. Upload project

```bash
# From your PC
scp -r ai-shorts-factory/ root@YOUR_VPS_IP:/opt/ai-shorts-factory
```

```bash
# SSH into VPS
ssh root@YOUR_VPS_IP
cd /opt/ai-shorts-factory
```

---

## 3. Run Ubuntu installer

```bash
sudo chmod +x deploy/ubuntu/*.sh
sudo bash deploy/ubuntu/run.sh
```

Or step by step:

```bash
sudo bash deploy/ubuntu/install.sh
sudo nano deploy/ubuntu/ngrok.yml    # paste ngrok authtoken
sudo nano .env
sudo bash deploy/ubuntu/setup-systemd.sh
sudo bash deploy/ubuntu/start.sh
```

---

## 4. Public dashboard link

```bash
sudo bash deploy/ubuntu/status.sh
```

Share: `https://xxxx.ngrok-free.app/dashboard`

Set in `.env` for a stable link:

```env
PUBLIC_URL=https://xxxx.ngrok-free.app
```

---

## Ubuntu service commands

```bash
sudo systemctl status ai-shorts-factory
sudo systemctl status ngrok-shortsfactory
sudo journalctl -u ai-shorts-factory -f
sudo bash deploy/ubuntu/stop.sh
sudo bash deploy/ubuntu/start.sh
```

Services auto-start on Ubuntu reboot.

---

## ngrok authtoken

1. https://ngrok.com → sign up  
2. https://dashboard.ngrok.com/get-started/your-authtoken  
3. Edit `/opt/ai-shorts-factory/deploy/ubuntu/ngrok.yml`

---

## Troubleshooting (Ubuntu)

| Issue | Fix |
|-------|-----|
| `Ubuntu only` error | Use Ubuntu 22.04/24.04, not Debian/CentOS |
| Python 3.12 missing on 22.04 | Installer adds deadsnakes PPA automatically |
| ffmpeg not found | `sudo apt install ffmpeg` |
| ngrok fails | Check authtoken in `ngrok.yml` |
| No public URL | `sudo systemctl restart ngrok-shortsfactory` |
