# Guion del video demo — Break & Repair (T2, Caso 2)

Demostración breve (~8–10 min) de la PoC. La graba una persona del equipo. Cada sección indica
qué mostrar y los comandos/pantallas. Todo en el laboratorio aislado (Caddy en
`https://helpdesk.test:8443`); los perfiles se cambian por variable de entorno y reinicio.

Preparación (antes de grabar, sin mostrar): laboratorio levantado (`bash scripts/dev.sh` o el
perfil correspondiente), navegador con la CA del laboratorio confiada.

## 1. El laboratorio y las dos variantes (~1 min)

- Muestra la aplicación en `https://helpdesk.test:8443/login/` e inicia sesión.
- Explica el concepto: una sola aplicación con **interruptores por control** (CT‑02…CT‑08) y
  perfiles; el perfil **A** es la variante vulnerable y el **C** la segura.
- Muestra la cabecera del perfil activo: `curl -sI --cacert .local/caddy-root.crt https://helpdesk.test:8443/login/ | grep -i x-lab-profile`.

## 2. The Break — ataques funcionando en A (~2 min)

Con el laboratorio en perfil **A** (`LAB_PROFILE=A bash scripts/dev.sh`):

- **XSS:** abre un ticket con un comentario del corpus (o una búsqueda) que inyecta el marcador
  inocuo; muestra en la consola del navegador la línea `LAB_XSS_MARKER:` y el atributo
  `data-lab-xss` en `<html>`: **el JavaScript se ejecutó**.
- **CSRF:** con la víctima autenticada, abre una página atacante
  (`https://attacker.test:8443/csrf/v1.html?id=2&estado=cerrado`); muestra que **el estado de
  T‑02 cambió** sin acción de la víctima.
- Recalca: el único efecto es el marcador inocuo / el cambio de estado por los endpoints
  legítimos; laboratorio aislado, datos ficticios.

## 3. The Repair — los mismos ataques bloqueados en C (~2 min)

Con el laboratorio en perfil **C** (`LAB_PROFILE=C bash scripts/dev.sh`; reinicio + nuevo login):

- Repite el **XSS**: ahora la carga aparece **como texto** (escapada) y NO se activa el marcador
  → barrera **escape (CT‑02)** / **DOM seguro (CT‑03)**; sin errores de CSP en consola.
- Repite el **CSRF**: la página atacante ya **no cambia** el estado → barrera **csrf_token
  (CT‑06)** y **fetch_metadata (CT‑07)**; y la cookie `SameSite` (CT‑08).
- Menciona que `experiments/evidencia_perfiles/consolidado.json` registra la barrera de cada
  bloqueo.

## 4. Una operación legítima sigue funcionando en C (~1 min)

- En perfil C, haz una operación legítima: busca un término con tildes y comillas, publica un
  comentario con apariencia de marcado, o edita el perfil; muestra que **funciona y el texto se
  conserva** (TAL = 1, TFR = 0). La seguridad no rompe el uso normal.

## 5. Métricas y figura de independencia (~1,5 min)

- Ejecuta `.venv/bin/python experiments/metricas.py` y muestra E_exp por perfil.
- Muestra `experiments/graficos/fig_b_independencia.png`: ê₁=0.733, ê₂=0.667, E_ind=0.911,
  E_exp(D1D2)=1.0, **Δ=+0.089** → los controles D1 y D2 son **complementarios** (sus fallos no
  se solapan) y el modelo de independencia **subestima** la protección real.
- Menciona la latencia: la sobrecarga de C frente a A en p95 es < 50 ms (H5), despreciable.

## 6. El componente de IA y su hallazgo (~1 min)

- Muestra `experiments/graficos/fig_d_reglas_vs_ia.png`: el analizador (qwen2.5:3b) queda por
  debajo de las reglas (recall 0.653 vs 0.901; H6 no se cumple) y es **manipulable**
  (resistencia a inyección 0.125); solo aporta en el grupo ambiguo.
- Conclusión: por eso el modelo **analiza y sugiere, pero no decide** ni está en la ruta de
  petición (III.f); toda recomendación pasa por aprobación humana.

## Cierre (~0,5 min)

Resume: Break & Repair demostrado; controles deterministas eficaces y de coste despreciable; la
IA como apoyo sugerido, nunca decisor. Remite al informe técnico (`docs/informe_tecnico_T2.md`).
