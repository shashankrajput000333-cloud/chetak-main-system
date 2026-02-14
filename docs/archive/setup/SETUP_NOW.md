# 🚀 Setup GitHub Repository Now!

## ⚠️ Important: Refresh PowerShell Environment

After installing GitHub CLI, you need to refresh your PowerShell session:

### Option 1: Restart PowerShell (Recommended)
1. Close this PowerShell window
2. Open a new PowerShell window
3. Navigate to your project: `cd advance-trading-app-cursor`
4. Run: `gh auth login`

### Option 2: Refresh Environment in Current Session
```powershell
# Refresh PATH
$env:Path = [System.Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path","User")

# Verify GitHub CLI
gh --version
```

---

## 🔐 Step 1: Authenticate with GitHub

```powershell
gh auth login
```

Follow the prompts:
1. Choose: **GitHub.com**
2. Choose: **HTTPS**
3. Choose: **Login with a web browser**
4. Copy the code shown
5. Press Enter to open browser
6. Paste code and authorize

---

## 📦 Step 2: Create Repository and Push

### Quick Method (One Command):

```powershell
cd advance-trading-app-cursor
gh repo create advance-trading-app-cursor --private --description "Advanced HFT Trading System for Indian Market" --source=. --remote=origin --push
```

This will:
- ✅ Create private repository
- ✅ Add remote
- ✅ Push all code

### Alternative: Use Our Script

```powershell
cd advance-trading-app-cursor
.\scripts\quick_github_setup.ps1
```

---

## ✅ Verification

After pushing:

```powershell
# View repository
gh repo view advance-trading-app-cursor

# Open in browser
gh repo view advance-trading-app-cursor --web
```

---

## 🆘 Troubleshooting

### "gh: command not found"
- **Solution**: Restart PowerShell or refresh PATH (see above)

### "Authentication required"
- **Solution**: Run `gh auth login`

### "Repository already exists"
- **Solution**: Just push: `git push -u origin main`

---

**Ready to go!** Restart PowerShell and follow the steps above. 🚀
