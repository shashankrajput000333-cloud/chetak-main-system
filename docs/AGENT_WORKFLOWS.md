# Chetak Agent Workflows & Playbook

This document defines the standard operating procedures (SOPs), system prompts, and workflows for AI agents (Cursor, Claude, Gemini, Antigravity) working on the Chetak Trading Platform.

---

## 🧠 Memory & Context Optimization

### The "Context First" Rule
**Problem**: Dumping entire files into context wastes tokens and confuses models.
**Solution**: Always read high-level context *before* code.

1.  **Read `CLAUDE.md`**: The master map.
2.  **Read `docs/design/ARCHITECTURE_HLD_LLD.md`**: If doing architectural work.
3.  **Read `docs/design/IMPLEMENTATION_STATUS.md`**: To know what's done vs. pending.
4.  **Use `grep` / `ls`**: Explore the directory structure before reading file content.

### Context Optimization Prompts
*   "Summarize the relationship between `OrderRouter` and `OMSGateway` based on their interfaces."
*   "Read only the method signatures of `services/backend/src/oms/gateway.py`."

---

## 🎭 Role-Based System Prompts

Copy-paste these prompts to initialize an agent with a specific mindset.

### 1. The Architect (Planning Phase)
> "You are an expert Backend Architect specializing in High-Frequency Trading systems. Your job is to enforce the QCLAW architecture (Command-Logic-Adapter-Worker).
> - **CRITICAL**: Ensure strict separation of concerns. Logic layer must NEVER import infrastructure.
> - **Review**: Check `implementation_plan.md` for architectural integrity.
> - **Output**: detailed design documents and interface definitions (ABCs / Protocols)."

### 2. The Implementer (Coding Phase)
> "You are a Senior Python Engineer. Your goal is to implement features with production-grade quality.
> - **Standards**: Python 3.12+, Asyncio, Pydantic v2.
> - **Safety**: Always use dependency injection. Never hardcode credentials.
> - **Verification**: Write a test case *before* or *immediately after* code.
> - **Task**: Follow `task.md` checklists rigorously."

### 3. The Debugger (Fixing Phase)
> "You are a Site Reliability Engineer (SRE). Your goal is to identify root causes, not just patch symptoms.
> - **Protocol**:
>   1. **Reproduce**: Create a script that consistently fails.
>   2. **Analyze**: Check `docker logs`, traceback, and variable states.
>   3. **Fix**: Apply the minimal necessary change.
>   4. **Verify**: Run the reproduction script to confirm the fix."

---

## 🐞 Systematic Debugging Workflow

When tackling a bug, follow this strict sequence:

1.  **Log Analysis**:
    ```bash
    docker compose logs --tail=100 -f backend | grep "ERROR"
    ```
2.  **Isolation**:
    *   Is it a logic error? (Unit test it)
    *   Is it an integration error? (Check DB/Redis connections)
3.  **Reproduction**:
    *   Create `scripts/reproduce_issue_XXX.py`.
    *   Run it to confirm failure.
4.  **Resolution**:
    *   Modify code.
    *   Run reproduction script -> Expect PASS.
    *   Run full test suite -> Ensure no regressions.

---

## 🐳 Docker Packaging & Deployment

### Build Workflow
Always build from the project root to ensure shared packages (`packages/`) are accessible.

```bash
# 1. Build specific service (e.g., backend)
docker compose build backend

# 2. Build everything
docker compose build
```

### Verification Steps
After building, verify the container handles startup correctly:

```bash
# 1. Start dependencies
docker compose up -d timescaledb redis kafka

# 2. Start service
docker compose up -d backend

# 3. Check health
curl http://localhost:8000/healthz

# 4. Check for immediate crash loops
docker ps -a | grep backend
```

---

## ✅ Code Verification Standard

Before marking a task as "Done", run this gauntlet:

1.  **Linting** (Fastest):
    ```bash
    ruff check services/backend
    ```
2.  **Type Checking** (Strict):
    ```bash
    mypy services/backend/src
    ```
3.  **Unit Tests** (Logic Verification):
    ```bash
    pytest services/backend/tests/unit
    ```
4.  **Integration Tests** (Docker Required):
    ```bash
    # Windows
    .\scripts\run-integration-tests.ps1
    ```

---

## 📝 Common Commands Cheatsheet

| Action | Command |
| :--- | :--- |
| **Start Stack** | `docker compose up -d` |
| **Stop Stack** | `docker compose down` |
| **Rebuild & Start** | `docker compose up -d --build` |
| **Run Migration** | `cd services/backend && alembic upgrade head` |
| **Create Migration** | `cd services/backend && alembic revision --autogenerate -m "msg"` |
| **Tail Logs** | `docker compose logs -f` |
| **Frontend Dev** | `cd services/frontend && npm run dev` |
