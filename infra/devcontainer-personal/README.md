# Plantilla del perfil Personal

Copia versionable y saneada de `.devcontainer/local/` (que está excluido de Git).
No contiene secretos: solo la definición del contenedor, la feature de Python
fijada por `devcontainer-lock.json` y las órdenes de apertura.

Esta carpeta está fuera de `.devcontainer/` a propósito: VS Code trata cualquier
`.devcontainer/*/devcontainer.json` como un perfil seleccionable y aparecería un
segundo «CBS07 T2 - Personal». Los archivos se usan **solo tras copiarlos** a
`.devcontainer/local/`; allí `dockerComposeFile: "../../compose.yaml"` apunta a
la raíz del proyecto. (Abiertos desde `infra/devcontainer-personal/`, la ruta
también apuntaría a la raíz por casualidad, pero ese no es el uso previsto.)

## Uso

En WSL (Ubuntu 24.04), desde la raíz del proyecto:

```bash
mkdir -p .devcontainer/local && cp infra/devcontainer-personal/devcontainer.json infra/devcontainer-personal/devcontainer-lock.json .devcontainer/local/
```

Después abre la carpeta con VS Code conectado a WSL y ejecuta
«Dev Containers: Reopen in Container». Esta carpeta no se usa directamente.

## Herramientas opcionales

El `postCreateCommand` instala Claude Code y Codex (versiones fijadas) y
configura `safe.directory`. Son herramientas personales y opcionales: no hace
falta autenticarlas para usar la aplicación. Si no las quieres, elimina esa
parte de `postCreateCommand` (y los volúmenes personales de `compose.yaml`
siguen siendo necesarios mientras se declaren allí).
