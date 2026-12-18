# HITO9_CIERRE — Reproducción, informe final y entrega

Fecha: 2026‑12‑18. Rama de trabajo: `hito9-informe` (desde `main`, con los hitos 2‑8 dentro).
Sin secretos. No se modificaron controles, protocolo ni evidencia; el T1 queda congelado.

Estados: HECHO / PARCIAL / PENDIENTE (acción del usuario).

## 1. Puntos del encargo

| Punto | Estado | Evidencia |
| --- | --- | --- |
| 2. Informe técnico final | HECHO | `docs/informe_tecnico_T2.md` (integra hitos 2‑8; cifras de `experiments/metricas.py`) |
| 2. T1 incluido en docs/ | HECHO | `docs/Informe_T1_Caso2_Grupo4.pdf` (congelado; confirma que es la versión final) |
| 3. Declaración de uso de IA completada | HECHO | `docs/declaracion_uso_ia.md` (componente evaluado vs apoyo al desarrollo vs decisiones del equipo; inventario; datos) |
| 4. Reproducibilidad (parte en contenedor) | HECHO | clon limpio + venv nuevo + `requirements.txt` → Django 5.2.20, **274 pruebas OK**, `metricas.py` reproduce §3.1 sin Ollama ni navegador |
| 4. Reproducción fuera del contenedor | PENDIENTE (usuario) | documentada en README con comandos (dev container, WSL, Caddy, CA, hosts de Windows, navegador, modelo en vivo) |
| 5. Guion del video | HECHO | `docs/guion_video.md` |
| 6. Auditoría de secretos (árbol + historial) | HECHO | sin archivos sensibles en el historial; solo el placeholder de `.env.example`; evidencia versionada limpia |
| 6. `.gitignore` cubre base/.local/secretos/venvs | HECHO | `git check-ignore` confirma db.sqlite3, .local/*, .venv*, `:Zone.Identifier` |
| 6. Licencia y README de nivel superior | HECHO | `LICENSE` (académica restrictiva); `README.md` con índice de entrega y estructura |
| 6. Repo con ambas variantes, config, pruebas, datos/evidencia, gráficos, guion | HECHO | ver estructura del README |
| 7. Fusión final a main | HECHO | merge «Hito 9 completo» (ver §4) |
| 7. Pasos para GitHub/compartir/video | HECHO (preparados) | §5 de este documento; sin ejecutar (no se hizo push) |

## 2. Verificación de reproducibilidad (dentro del contenedor)

Clon limpio del repositorio en un directorio temporal, siguiendo solo el README:

- `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` → Django 5.2.20 (deps
  fijadas).
- `.local/django.env` con una `SECRET_KEY` desechable (generada según el README).
- `.venv/bin/python manage.py test` → **Ran 274 tests, OK**.
- `.venv/bin/python experiments/metricas.py` → reproduce las cifras del hito 8 (incluida la
  independencia §3.1: ê₁=0.733, ê₂=0.667, E_ind=0.911, E_exp=1.0, Δ=+0.089) **sin Ollama ni
  navegador**, desde `experiments/evidencia_*` versionada.

No verificable desde el contenedor (queda como pasos del usuario, documentados en el README con
comandos exactos): instalación del Dev Container desde cero, WSL, Caddy, exportación/confianza de
la CA, `hosts` de Windows, la corrida de navegador (Playwright) y el modelo de Ollama en vivo.

## 3. Auditoría de secretos

- **Historial de git:** ningún archivo sensible fue añadido nunca (`django.env`, `db.sqlite3`,
  credenciales, claves de Caddy). La única coincidencia de patrón es el placeholder
  `DJANGO_SECRET_KEY=reemplazar-por-...` de `.env.example` (no es un secreto).
- **Árbol de trabajo:** `.gitignore` cubre `db.sqlite3`/`*.sqlite3`, `.local/`, `.env`/`.env.*`
  (salvo `.env.example`), `.venv*`, claves/certificados y `:Zone.Identifier`.
- **Evidencia versionada** (`experiments/evidencia_*`, gráficos): sin cookies, tokens, nonces ni
  contraseñas (verificado por grep).

## 4. Fusión final

`hito9-informe` → `main`, merge «Hito 9 completo» (sin fast‑forward). Suite 274 OK en `main`.
`db.sqlite3` sin cambios (sha256 `25becfca…`). No se hizo push.

## 5. Pasos para el usuario (no ejecutados por el asistente)

### 5.1 Crear el repositorio PRIVADO en GitHub y primer push (desde `main`)

Con GitHub CLI (`gh`; si no está, usa la alternativa web):

```bash
cd <RUTA_DEL_REPOSITORIO>           # la carpeta del proyecto en WSL
gh auth login                        # si aún no has iniciado sesión
gh repo create <USUARIO_GH>/cbs07-t2 --private --source=. --remote=origin
git push -u origin main              # publica la rama de entrega
# opcional, para conservar el historial por hito:
git push origin --all
```

Alternativa sin `gh` (web): crea en github.com un repo **privado** vacío `cbs07-t2`, y luego:

```bash
cd <RUTA_DEL_REPOSITORIO>
git remote add origin git@github.com:<USUARIO_GH>/cbs07-t2.git   # o la URL https
git push -u origin main
```

Nota: `.local/`, `db.sqlite3`, los secretos y los `.venv*` están en `.gitignore`, así que no se
suben. El cambio local de `Abrir_entorno.txt` está marcado `assume-unchanged` y la versión
publicada usa `<RUTA_DEL_REPOSITORIO>`.

### 5.2 Compartir con el docente

```bash
gh repo add-collaborator <USUARIO_GH>/cbs07-t2 <USUARIO_GH_DOCENTE> --permission read
```

O por web: Settings → Collaborators → Add people → usuario del docente (permiso de lectura). Hazlo
**en el momento de la entrega**.

### 5.3 Grabar el video

Sigue `docs/guion_video.md` (Break & Repair, ~8–10 min): laboratorio y variantes; XSS y CSRF en A;
los mismos bloqueados en C con su barrera; una operación legítima en C; métricas y la figura de
independencia; y el componente de IA con su hallazgo (es manipulable, por eso no decide).

## 6. Lista de verificación final de la entrega (Anexo 2)

| Elemento | Estado |
| --- | --- |
| T1 corregido (congelado) | HECHO en repo (`docs/Informe_T1_Caso2_Grupo4.pdf`; el usuario confirma versión final) |
| Informe técnico del T2 | HECHO (`docs/informe_tecnico_T2.md`) |
| Repositorio con las dos variantes (A vulnerable / C segura) | HECHO (controles conmutables por perfil) |
| Configuraciones (Caddy, Compose, Dev Container, protocolo) | HECHO |
| Pruebas (274) | HECHO (verde) |
| Datos y evidencias (consolidado, latencia, IA, resúmenes por perfil) | HECHO (`experiments/evidencia_*`) |
| Gráficos | HECHO (`experiments/graficos/`) |
| Demostración Break & Repair | HECHO (arneses y guion); **grabar el video → usuario** |
| Declaración de uso de IA | HECHO (`docs/declaracion_uso_ia.md`) |
| Video | PENDIENTE (acción del usuario, §5.3) |
| Repositorio privado en GitHub y compartir con el docente | PENDIENTE (acción del usuario, §5.1–5.2) |

## 7. PENDIENTE (acciones del usuario)

- Confirmar que `docs/Informe_T1_Caso2_Grupo4.pdf` es la versión **corregida/final** del T1 (si
  hay una más reciente, reemplazar el archivo y volver a commitear).
- Crear el repositorio privado, hacer push y compartir con el docente (§5.1–5.2).
- Grabar y entregar el video (§5.3).
- Opcional: reproducir la instalación limpia completa (Dev Container/WSL/Caddy/Windows) siguiendo
  el README.
