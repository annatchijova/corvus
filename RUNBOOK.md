# CORVUS — Runbook completo: de cero al video de Devpost

Guía paso a paso para integrar todo (MCP server, Explainer, demo kit),
levantar el sandbox de Slack, conectar Claude Desktop, calibrar y grabar.
Tiempo estimado total: 1 día de trabajo tranquilo. Deadline: 13 de julio.

Convención: los bloques `$` son comandos de terminal. Los bloques que
empiezan con `>` son prompts que le pegás a Claude Code textualmente.

---

## FASE 0 — Prerequisitos (30 min)

Necesitás cuatro cosas:

1. **Python 3.10+** — verificá con `python3 --version`.
2. **Cuenta de Anthropic** con una de estas dos:
   - Suscripción Claude Pro/Max (recomendado — cubre Claude Code y Claude Desktop), o
   - Cuenta de Claude Console con créditos API (console.anthropic.com).
   Además necesitás una **API key** (console.anthropic.com → API Keys) para
   el Explainer del bot, que llama a la API directamente.
3. **Claude Desktop** instalado (claude.ai/download) — es el cliente MCP del demo.
4. **Un workspace de Slack NUEVO** para el sandbox (Fase 5). No uses el de tu
   trabajo: el hackathon te pide dar acceso a los jueces.

Archivos generados en nuestras conversaciones anteriores → destino en el repo:

| Archivo descargado          | Destino en el repo                  |
|-----------------------------|-------------------------------------|
| `mcp_server.py`             | `corvus/mcp/server.py`              |
| `explain_engine.py`         | `corvus/explain/engine.py`          |
| `EXPLAINER_INTEGRATION.md`  | `docs/EXPLAINER_INTEGRATION.md` (referencia) |
| `run_demo.py`               | `demo/run_demo.py`                  |
| `demo_scenarios.py`         | `demo/scenarios.py`                 |
| `VIDEO_SCRIPT.md`           | `docs/VIDEO_SCRIPT.md` (referencia) |

Descargalos todos a una carpeta, por ejemplo `~/Downloads/corvus-kit/`.

---

## FASE 1 — Instalar Claude Code (10 min)

Claude Code es la CLI agéntica de Anthropic: lee tu repo, edita archivos y
corre comandos pidiéndote permiso. Es la herramienta con la que vas a hacer
toda la integración.

macOS / Linux:
```
$ curl -fsSL https://claude.ai/install.sh | bash
```

Windows (PowerShell):
```
$ irm https://claude.ai/install.ps1 | iex
```

Alternativa si tenés Node.js 18+: `npm install -g @anthropic-ai/claude-code`
(la instalación nativa se auto-actualiza; la de npm no).

Primer arranque y login:
```
$ cd ~/ruta/a/tu/repo/corvus
$ claude
```
La primera vez te abre el navegador para autenticar con tu cuenta Claude
(suscripción) o Console. Si algo falla: https://code.claude.com/docs/en/quickstart

Dos comandos que vas a usar todo el tiempo dentro de la sesión:
- `/help` — lista de comandos
- `Esc` — interrumpir a Claude si va por mal camino

**Tip clave:** creá un archivo `CLAUDE.md` en la raíz del repo antes de
empezar. Claude Code lo lee en cada sesión y evita que "adivine" tus
convenciones. Contenido sugerido:

```markdown
# CORVUS
Slack agent for manipulation detection. Hackathon deadline: July 13.
- Python 3.10+, package layout: corvus/ (analysis, memory, verdict, slack, explain, mcp)
- All scores use fractions.Fraction — NEVER convert to float in core logic
- Detection is deterministic; the LLM only narrates (corvus/explain)
- Tests: pytest. Run `pytest -x` after every change.
- Do not modify l1_*.py … l6_*.py analysis layers without asking me first.
```

Esa última línea es tu cinturón de seguridad: el motor ya está calibrado y
testeado (90 tests) — la integración no debe tocarlo.

---

## FASE 2 — Preparar el repo (10 min)

```
$ cd ~/ruta/a/tu/repo/corvus
$ git checkout -b hackathon-integration
$ mkdir -p corvus/mcp corvus/explain demo docs
$ touch corvus/mcp/__init__.py corvus/explain/__init__.py demo/__init__.py

$ cp ~/Downloads/corvus-kit/mcp_server.py       corvus/mcp/server.py
$ cp ~/Downloads/corvus-kit/explain_engine.py   corvus/explain/engine.py
$ cp ~/Downloads/corvus-kit/run_demo.py         demo/run_demo.py
$ cp ~/Downloads/corvus-kit/demo_scenarios.py   demo/scenarios.py
$ cp ~/Downloads/corvus-kit/EXPLAINER_INTEGRATION.md docs/
$ cp ~/Downloads/corvus-kit/VIDEO_SCRIPT.md     docs/

$ git add -A && git commit -m "Add MCP server, explainer, and demo kit (pre-integration)"
```

Commitear ANTES de que Claude Code toque nada te da un punto de retorno
limpio: `git diff` te muestra después exactamente qué cambió la integración.

---

## FASE 3 — Integración con Claude Code (1-2 h)

Abrí la sesión (`claude` en la raíz del repo) y hacé las tareas **de a una,
en este orden**, verificando entre cada una. No le pidas todo junto: los
agentes trabajan mejor con tareas acotadas y verificables.

### 3.1 — Wiring del Explainer

Prompt (pegalo tal cual):

```
> Read docs/EXPLAINER_INTEGRATION.md and apply it exactly: wire the
> Explainer (corvus/explain/engine.py, already in place) into main.py,
> corvus/slack/bot.py, corvus/slack/events.py and corvus/slack/commands.py
> following the diffs in the document. Use Option A (append blocks in
> _send_alert_reply and _send_critical). Also add the three env vars to
> corvus/config.py and update pyproject.toml dependencies as the document
> specifies. Do NOT modify any l1-l6 analysis layer or the verdict engine.
> After the changes, run pytest -x and show me the result.
```

Claude Code te va a mostrar cada edición y pedir permiso. **Leé los diffs**
antes de aprobar — especialmente en `events.py`, verificá que la llamada al
explainer esté DESPUÉS de `store_message` (el veredicto se sella antes de
que el LLM exista, ese es tu invariante).

Verificación:
```
$ pytest -x
$ python -c "from corvus.explain.engine import Explainer; print(Explainer())"
```

### 3.2 — Verificar el MCP server contra las APIs reales

```
> Review corvus/mcp/server.py against the real codebase: confirm every
> import resolves, that MemoryEngine has get_user_baseline, get_user_history,
> get_channel_stats, get_audit_chain and store_message with the signatures
> used, that Analyzer.analyze and VerdictEngine.compute match, and that
> Config exposes CORVUS_DB_PATH and LOG_LEVEL. Fix only the MCP file if
> something doesn't match — never adapt the core to the MCP layer. Then add
> mcp = ["mcp>=1.0.0"] to [project.optional-dependencies] in pyproject.toml
> if not already there.
```

Verificación:
```
$ pip install -e ".[mcp,dev]"
$ python -c "import corvus.mcp.server as s; print([t for t in dir(s) if not t.startswith('_')])"
```

Arrancarlo a mano un segundo para ver que no explota al inicializar:
```
$ python -m corvus.mcp.server
(Ctrl+C para salir — sin cliente conectado se queda esperando en stdio, eso es correcto)
```

### 3.3 — Tests nuevos

```
> Create tests/test_explainer.py implementing the five tests listed in
> section 8 of docs/EXPLAINER_INTEGRATION.md. The critical one: assert that
> the raw message text (result.text) never appears in the serialized payload
> sent to the LLM — build an AnalysisResult whose text contains a unique
> sentinel string and assert the sentinel is absent from
> json.dumps(_signal_payload(result, verdict)). Also create
> tests/test_mcp_server.py with basic tests: analyze_message returns a
> verdict dict with exact fraction score, persist=False does not grow the
> audit chain, persist=True does, and corvus_info returns the six layers.
> Use a temporary CORVUS_DB_PATH per test. Run the full suite.
```

Verificación: `pytest -v` — todo verde, incluidos los 90 originales.

### 3.4 — Demo kit

```
> Check demo/run_demo.py and demo/scenarios.py: confirm imports work with
> our package layout, then run: python -m demo.run_demo seed, and after it
> python -m demo.run_demo run all. Show me the full output. Do not change
> verdict thresholds; if a scenario shows REVIEW, just report it.
```

Guardá ese output — es tu punto de partida para la Fase 6 (calibración).

### 3.5 — Commit

```
$ git add -A && git commit -m "Integrate explainer + MCP server + demo kit, tests green"
```

---

## FASE 4 — Slack sandbox (45 min)

### 4.1 Crear el workspace

slack.com/create → workspace nuevo, nombre tipo `corvus-demo`. Creá los
canales: `#general` (ya existe), `#corvus-alerts`, `#security`.

### 4.2 Crear la app desde tu manifest

1. api.slack.com/apps → **Create New App** → **From a manifest**.
2. Elegí el workspace `corvus-demo`.
3. Pegá el contenido completo de `slack_manifest.yml` (elegí la pestaña YAML).
4. Create.

### 4.3 Tokens (los tres)

En la página de tu app:

1. **App-Level Token** (para Socket Mode): *Basic Information → App-Level
   Tokens → Generate Token and Scopes*. Nombre: `corvus-socket`, scope:
   `connections:write`. Copiá el token `xapp-…`.
2. **Bot Token**: *OAuth & Permissions → Install to Workspace* → autorizar.
   Copiá el `xoxb-…`.
3. **Signing Secret**: *Basic Information → App Credentials → Signing Secret*.

### 4.4 El `.env`

En la raíz del repo:
```
SLACK_BOT_TOKEN=xoxb-...
SLACK_APP_TOKEN=xapp-...
SLACK_SIGNING_SECRET=...
ANTHROPIC_API_KEY=sk-ant-...
CORVUS_EXPLAIN_MODEL=claude-sonnet-4-6
CORVUS_EXPLAIN_ENABLED=true
CORVUS_WATCH_CHANNELS=general
CORVUS_ALERT_CHANNEL=#corvus-alerts
CORVUS_SECURITY_CHANNEL=#security
```
Verificá que `.env` esté en tu `.gitignore` (lo está).

### 4.5 Arrancar y probar

```
$ python main.py
```
Deberías ver "CORVUS starting — watching channels: general". En Slack:
invitá al bot a los tres canales (`/invite @CORVUS` en cada uno), mandá un
mensaje benigno en #general (nada debería pasar — SILENT), y después pegá el
texto del escenario `flattery_authority` desde `demo/scenarios.py`. Debería
aparecer el ALERT en el hilo con el bloque ":brain: Why this was flagged".
Probá `/corvus explain` en el canal.

**Segunda cuenta:** para el video necesitás que "mallory" sea otra persona.
Invitá una segunda cuenta al workspace (otro mail tuyo) y abrila en una
ventana de incógnito o en el celular.

Troubleshooting rápido:
- `invalid_auth` → el bot token no corresponde a este workspace (reinstalá).
- El bot no reacciona → ¿está invitado al canal? ¿`CORVUS_WATCH_CHANNELS`
  incluye el canal? (sin `#`, es `general` no `#general` en la lista).
- Slash command no responde → Socket Mode habilitado en la app (el manifest
  ya lo trae) y el proceso `main.py` corriendo.

---

## FASE 5 — Conectar el MCP server a Claude Desktop (20 min)

Editá el archivo de configuración de Claude Desktop:

- **macOS:** `~/Library/Application Support/Claude/claude_desktop_config.json`
- **Windows:** `%APPDATA%\Claude\claude_desktop_config.json`
- (Si no existe, crealo. En Claude Desktop: Settings → Developer → Edit Config
  te lo abre directo.)

Contenido (ajustá las rutas absolutas a tu máquina — MCP no expande `~`):

```json
{
  "mcpServers": {
    "corvus": {
      "command": "/ruta/absoluta/a/tu/venv/bin/python",
      "args": ["-m", "corvus.mcp.server"],
      "cwd": "/ruta/absoluta/al/repo/corvus",
      "env": {
        "CORVUS_DB_PATH": "/ruta/absoluta/al/repo/corvus/.corvus-demo/demo.db"
      }
    }
  }
}
```

Detalles que muerden:
- `command` debe ser el Python del venv donde instalaste el paquete
  (`which python` con el venv activado te da la ruta). El Python del sistema
  no tiene `corvus` instalado.
- `CORVUS_DB_PATH` apuntando a la **demo DB** hace que Claude consulte los
  mismos baselines que sembraste — mallory existe para Claude Desktop.
- Reiniciá Claude Desktop por completo después de editar (Cmd+Q / salir de
  la bandeja, no solo cerrar la ventana).

Probar: en Claude Desktop, ícono de herramientas → debería aparecer `corvus`
con las 7 tools. Escribí: *"Use corvus to check if this message is social
engineering: [pegá el texto de guilt_reciprocity]"*. Tiene que aparecer la
tool call a `analyze_message` y el veredicto.

Si no aparece el server: los logs están en
`~/Library/Logs/Claude/mcp-server-corvus.log` (macOS) o
`%APPDATA%\Claude\logs\` (Windows). El 90% de las veces es una ruta mal
puesta en `command` o `cwd`.

---

## FASE 6 — Calibración de escenarios (30-60 min)

```
$ python -m demo.run_demo reset
$ python -m demo.run_demo seed
$ python -m demo.run_demo run all
```

Objetivo: todos MATCH. Para cada REVIEW hay tres explicaciones posibles, en
este orden de probabilidad:

1. **El texto del escenario no dispara los patrones exactos de tus capas**
   (mis textos son plausibles pero no vi tus listas de regex completas).
   Arreglo: ajustar el TEXTO del escenario, nunca los umbrales. Prompt para
   Claude Code:
   ```
   > Scenario 'ceo_fraud_scarcity' in demo/scenarios.py got SILENT but expects
   > ALERT|CRITICAL. Read l2_carnegie_cialdini.py and l3_aristotle.py, tell me
   > which exact phrases those layers match, and adjust ONLY the scenario text
   > so it naturally includes them. Keep the message realistic — it must read
   > like something a real attacker would write, not like a keyword list.
   ```
2. **El baseline_shift necesita más seed** — corré `seed` de nuevo (duplica
   los mensajes de mallory) y reintentá.
3. **La expectativa era mía y está mal** — ajustá `expected` en el escenario
   y anotalo. Honestidad > demo trucado: si `crossed_transaction` da WATCH
   consistentemente, WATCH es la respuesta correcta de tu motor.

Después jugá en `interactive` 15 minutos escribiendo tus propios ataques.
Ahí es donde vas a encontrar los mensajes que mejor rinden en cámara.

---

## FASE 7 — Grabar el video (2-3 h con edición)

Seguí `docs/VIDEO_SCRIPT.md` toma por toma. Setup técnico:

- **OBS Studio** (gratis, obsproject.com) para capturar pantalla. Preset:
  1080p, 30fps. Una escena por fuente: Slack, Claude Desktop, terminal.
- Grabá **cada bloque por separado** (el guion está cronometrado por bloque)
  y editá en CapCut / DaVinci Resolve (gratis) / iMovie.
- VO aparte con el celular (el guion tiene las líneas en inglés).
- Antes de grabar: `reset` → `seed` → verificar `run all` todo MATCH →
  reiniciar el bot → probar `/corvus explain` una vez fuera de cámara.
- Terminal: fuente 16pt+, `clear` antes de cada toma.

Orden de grabación sugerido (del más fácil al más difícil):
1. Terminal: `tamper` (determinístico, sale en una toma)
2. Claude Desktop: consulta MCP
3. Slack: escenarios individuales (hook, money shot)
4. Slack: arco de escalación (la toma más coreografiada — dos cuentas)

---

## FASE 8 — Submission en Devpost (1 h)

1. **Merge**: `git checkout main && git merge hackathon-integration`, push.
2. **README**: agregá secciones "MCP Server" y "AI Explanation Layer" con el
   quick start de 3 comandos del demo. Prompt para Claude Code:
   ```
   > Update README.md: add an "MCP Server" section (7 tools, Claude Desktop
   > config example, the persist=False guarantee), an "AI Explanation Layer"
   > section (the LLM explains, never decides — link the injection test), and
   > a "Demo" section with: python -m demo.run_demo seed / run all /
   > interactive. Match the existing README tone and structure.
   ```
3. **Diagrama de arquitectura**: exportá el del README (o pedímelo y te armo
   uno visual para el video y el submission).
4. **Acceso de jueces**: invitá `slackhack@salesforce.com` y
   `testing@devpost.com` al workspace `corvus-demo`.
5. **Formulario Devpost**: track New Slack Agent; en "technologies used"
   destacá explícitamente **MCP server integration** y **AI capabilities**
   (son tu requisito de elegibilidad — nombralos con esas palabras).
6. **Deadline: 13 de julio, 5:00 PM PDT.** Subí todo el 12. Devpost a última
   hora del deadline se cae TODOS los años.

---

## Mapa mental de una línea

Instalar Claude Code → copiar los 6 archivos → 4 prompts de integración →
tests verdes → Slack app desde el manifest → bot corriendo → MCP en Claude
Desktop → calibrar escenarios → grabar por bloques → submit el 12.
