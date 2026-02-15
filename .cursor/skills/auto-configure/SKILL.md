---
name: auto-configure
description: Self-adapting configuration that auto-detects project characteristics, languages, frameworks, architecture patterns, and tools. Dynamically applies appropriate rules and settings based on what's actually in the codebase. Run on session start or when project structure changes.
---

# Auto-Configure Skill

Automatically detect project characteristics and adapt configuration.

## When to Use

- On first session with a project
- When project structure changes significantly
- When switching between different parts of a monorepo
- When unsure which rules apply
- Periodically to validate configuration

## Detection Process

### Phase 1: Environment Detection

```yaml
Detect:
  - Operating System (Windows/Linux/macOS)
  - Shell type (bash/zsh/powershell)
  - Package managers available
  - Git configuration
  - IDE/Editor context
```

### Phase 2: Language Detection

Scan for language indicators:

```yaml
Python:
  Files: "*.py", "pyproject.toml", "requirements.txt"
  Version: Check "python --version" or pyproject.toml

TypeScript:
  Files: "*.ts", "*.tsx", "tsconfig.json"
  Version: Check package.json

Go:
  Files: "*.go", "go.mod", "go.sum"

Rust:
  Files: "*.rs", "Cargo.toml"

Java/Kotlin:
  Files: "*.java", "*.kt", "build.gradle", "pom.xml"
```

### Phase 3: Framework Detection

For each detected language, identify frameworks:

```yaml
Python Frameworks:
  FastAPI: "fastapi" in requirements, "from fastapi import"
  Django: "django" in requirements, "DJANGO_SETTINGS"
  Flask: "flask" in requirements
  Celery: "celery" in requirements
  SQLAlchemy: "sqlalchemy" in requirements
  Pydantic: "pydantic" in requirements

TypeScript Frameworks:
  React: "react" in package.json, "*.tsx" files
  Vue: "vue" in package.json, "*.vue" files
  Next.js: "next" in package.json
  Express: "express" in package.json
  NestJS: "@nestjs" in package.json
```

### Phase 4: Architecture Detection

```yaml
Monorepo Indicators:
  - packages/ directory with multiple subdirs
  - services/ directory with multiple subdirs
  - lerna.json, pnpm-workspace.yaml, nx.json
  - Multiple package.json or pyproject.toml files

Microservices Indicators:
  - docker-compose.yml with multiple services
  - kubernetes/ or k8s/ directory
  - Multiple Dockerfiles
  - Service mesh config (istio, linkerd)

Layered Architecture:
  - api/, routes/, endpoints/ → Presentation
  - services/, use_cases/ → Application
  - domain/, models/, entities/ → Domain
  - repositories/, adapters/ → Infrastructure
  - tasks/, workers/, jobs/ → Background

DDD Indicators:
  - aggregates/, entities/, value_objects/
  - domain_events/, commands/, queries/
  - bounded_contexts/

Event-Driven:
  - Kafka, RabbitMQ, Redis Pub/Sub usage
  - events/, handlers/, listeners/
```

### Phase 5: Tool Detection

```yaml
Linting:
  Python: ruff, flake8, pylint (check config files)
  TypeScript: eslint, biome (check config files)

Formatting:
  Python: black, autopep8, yapf
  TypeScript: prettier, biome

Type Checking:
  Python: mypy, pyright
  TypeScript: tsc (tsconfig.json)

Testing:
  Python: pytest, unittest
  TypeScript: jest, vitest, mocha

CI/CD:
  GitHub Actions: .github/workflows/
  GitLab CI: .gitlab-ci.yml
  Jenkins: Jenkinsfile
```

### Phase 6: Database Detection

```yaml
Relational:
  PostgreSQL: asyncpg, psycopg, sqlalchemy+postgresql
  MySQL: pymysql, mysql-connector
  SQLite: sqlite3, aiosqlite

NoSQL:
  MongoDB: pymongo, motor
  Redis: redis, aioredis

Message Queues:
  Kafka: aiokafka, confluent-kafka
  RabbitMQ: pika, aio-pika

Time-Series:
  TimescaleDB: timescaledb in compose, hypertable usage
  InfluxDB: influxdb-client
```

## Adaptive Configuration

### Dynamic Rule Selection

Based on detection, automatically apply:

```python
def select_rules(detection_result):
    rules = ["design-patterns.mdc", "development-workflow.mdc"]

    # Language-specific
    if "python" in detection_result.languages:
        rules.append("python-backend.mdc")
        if detection_result.has_fastapi:
            rules.append("fastapi-patterns.mdc")

    if "typescript" in detection_result.languages:
        if detection_result.has_react:
            rules.append("react-frontend.mdc")

    # Architecture-specific
    if detection_result.is_microservices:
        rules.append("reliability-observability.mdc")

    # Security always
    rules.append("security-practices.mdc")

    return rules
```

### Environment-Specific Defaults

```yaml
Development:
  log_level: DEBUG
  hot_reload: true
  mock_external: true
  strict_validation: false

Staging:
  log_level: INFO
  hot_reload: false
  mock_external: false
  strict_validation: true

Production:
  log_level: WARNING
  hot_reload: false
  mock_external: false
  strict_validation: true
  require_auth: true
  rate_limiting: true
```

### Adaptive Thresholds

```yaml
# Adjust based on project maturity
New Project (< 3 months):
  test_coverage_target: 70%
  doc_requirement: "public APIs only"

Mature Project (3-12 months):
  test_coverage_target: 80%
  doc_requirement: "all modules"

Legacy Project (> 12 months):
  test_coverage_target: 60%  # Pragmatic
  doc_requirement: "new code only"
```

### Monorepo Adaptation

```yaml
# Per-package detection
packages/
  chetak-strategies/
    - Python library
    - Apply: library-patterns
  chetak-models/
    - Shared types
    - Apply: strict-typing

services/
  backend/
    - FastAPI service
    - Apply: python-backend, security-practices
  frontend/
    - React app
    - Apply: react-frontend
```

## Output: Project Profile

```markdown
# Project Profile: {project_name}

## Detected Characteristics

### Languages
| Language | Version | Confidence |
|----------|---------|------------|
| Python | 3.11+ | High |
| TypeScript | 5.x | High |

### Frameworks
| Framework | Language | Usage |
|-----------|----------|-------|
| FastAPI | Python | Backend API |
| React | TypeScript | Frontend |
| Celery | Python | Background tasks |

### Architecture
- **Type**: Monorepo + Microservices
- **Pattern**: Layered Architecture
- **Services**: 6 detected

### Infrastructure
- **Container**: Docker, Docker Compose
- **Database**: PostgreSQL (TimescaleDB), Redis
- **Message Queue**: Kafka
- **CI/CD**: GitHub Actions

### Tools
| Category | Tool | Config |
|----------|------|--------|
| Lint | ruff | pyproject.toml |
| Format | black | pyproject.toml |
| Type Check | mypy | pyproject.toml |
| Test | pytest | pytest.ini |

## Applied Configuration

### Rules Loaded
1. design-patterns.mdc
2. development-workflow.mdc
3. python-backend.mdc
4. react-frontend.mdc
5. reliability-observability.mdc
6. security-practices.mdc

### Adaptive Settings
| Setting | Value | Reason |
|---------|-------|--------|
| maxFileLines | 300 | Standard |
| testCoverage | 80% | Mature project |
| asyncRequired | true | FastAPI detected |
| strictTypes | true | mypy detected |

### Commands Configured
| Action | Command |
|--------|---------|
| Lint | `ruff check .` |
| Format | `black .` |
| Test | `pytest tests/ -v` |
| Type Check | `mypy src/` |

## Recommendations

### Missing Configurations
- [ ] No .pre-commit-config.yaml detected
- [ ] No dependabot.yml detected

### Suggested Improvements
- Add pre-commit hooks for consistency
- Configure dependabot for security updates
```

## Self-Healing Configuration

### Detect Configuration Drift

```yaml
Check for:
  - Rules referencing missing files
  - Outdated tool versions
  - Conflicting settings
  - Missing required configs

Auto-fix:
  - Update paths to match current structure
  - Suggest tool upgrades
  - Resolve conflicts (prefer specific over general)
  - Generate missing configs from templates
```

### Handle Missing Tools

```yaml
If tool not found:
  1. Check if alternative exists
  2. Suggest installation command
  3. Use fallback configuration

Example:
  ruff not found:
    - Check for flake8
    - If neither: suggest "pip install ruff"
    - Fallback: skip linting step
```

### Adapt to Changes

```yaml
On file change:
  - Re-scan affected directory
  - Update language/framework detection
  - Adjust rules if needed

On dependency change:
  - Re-detect frameworks
  - Update tool configuration
  - Refresh commands
```

## Integration

### On Session Start

```python
async def on_session_start():
    # 1. Detect environment
    env = detect_environment()

    # 2. Detect project characteristics
    project = detect_project(env.working_dir)

    # 3. Select applicable rules
    rules = select_rules(project)

    # 4. Apply configuration
    apply_configuration(rules, project)

    # 5. Report findings
    report_profile(project)
```

### On Context Switch

```python
async def on_file_open(file_path):
    # Detect language/framework for this file
    context = detect_file_context(file_path)

    # Load relevant rules
    if context.language != current_context.language:
        load_rules_for(context.language)

    # Adjust settings
    apply_context_settings(context)
```

## Quick Commands

```bash
# Full detection and configuration
/auto-configure

# Detect only, don't apply
/auto-configure --detect-only

# Force re-detection
/auto-configure --refresh

# Show current profile
/auto-configure --status

# Validate configuration
/auto-configure --validate
```

## Fallback Defaults

When detection is uncertain:

```yaml
Default Assumptions:
  - Language: Infer from file being edited
  - Architecture: Assume layered
  - Testing: Assume pytest (Python), jest (TS)
  - Formatting: Apply consistent defaults

Always Apply:
  - design-patterns.mdc (universal)
  - development-workflow.mdc (universal)
  - security-practices.mdc (universal)
```
