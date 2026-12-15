# Cómo instalar PMC Web en tu computadora

Esta guía es para la **primera instalación**. Después de hacerla, para usar la
app solo vas a necesitar hacer doble clic en el icono "PMC" del escritorio.

> **Preguntas comunes**
> - *¿Cuánto tarda?* La primera vez, entre 5 y 15 minutos (sobre todo bajando Python y Node).
> - *¿Necesito ser administrador?* Idealmente sí, para que Windows pueda instalar
>   Python y Node si no los tenés. Si no sos admin, avisale a sistemas.
> - *¿Reemplaza al Excel que uso?* Sí. El cálculo da los mismos números; está
>   verificado línea por línea contra tu `Modelo_PMC.xlsx`.

## Paso 1 — Sincronizar la carpeta compartida

Juan creó una carpeta en SharePoint donde se dejan los exportes del sistema.
Para que aparezca en tu computadora como una carpeta común:

1. Abrí el link del SharePoint que te pasó Juan.
2. Arriba, cerca de "Compartir", hacé clic en **Sincronizar** (o
   **Agregar acceso directo a Mis archivos** / **Add shortcut to OneDrive**,
   depende de la versión).
3. Esperá 1 o 2 minutos. OneDrive va a bajar la estructura de carpetas.
4. Abrí el Explorador de archivos (tecla Windows + E). En la barra izquierda
   te tiene que aparecer **OneDrive - Corporacion America SA** con una
   subcarpeta **PMC** adentro.
5. Anotá esa ruta. En los equipos de Juan es:

   `C:\Users\tu-usuario\OneDrive - Corporacion America SA\PMC`

   Reemplazá `tu-usuario` por tu nombre de usuario de Windows.

Vas a necesitar esa ruta en el paso 4.

## Paso 2 — Descargar PMC Web

1. Abrí el link de GitHub que te pasó Juan.
2. Arriba a la derecha, hacé clic en el botón verde **Code**, después en
   **Download ZIP**.
3. Descomprimí el ZIP en algún lugar fácil, por ejemplo
   `C:\Users\tu-usuario\Documentos\pmc-web`.

> Alternativa: si tenés Git instalado, podés hacer `git clone <url>`. Pero no
> es obligatorio.

## Paso 3 — Ejecutar el instalador

1. Entrá a la carpeta `pmc-web` que recién descomprimiste.
2. Hacé doble clic en **instalar.cmd**.
3. Se abre una ventana negra. No la cierres hasta que termine.

El instalador hace varias cosas en orden:

- **Verifica Python.** Si no está instalado, va a intentar instalarlo
  automáticamente. La primera vez vas a ver una ventana de Windows pidiendo
  permiso: acepta. Cuando termine, el instalador te va a pedir que cierres la
  ventana y vuelvas a hacer doble clic en `instalar.cmd`.
- **Verifica Node.js.** Igual que Python: si falta, lo instala.
- **Prepara el entorno.** Descarga las librerías que necesita la app
  (toma unos minutos la primera vez).
- **Te pide la ruta de la carpeta PMC.** Pegá la ruta que anotaste en el
  Paso 1 y apretá Enter. Si te equivocás, podés volver a correr el instalador.
- **Crea el acceso directo "PMC"** en el escritorio.

Cuando termina, muestra:

```
============================================================================
 INSTALACION COMPLETA
============================================================================

 Abri "PMC" desde el escritorio para arrancar la app.
 Guia de uso: docs\guia_uso_app.pdf
```

Apretá cualquier tecla para cerrar la ventana.

## Paso 4 — Abrir la app

1. En el escritorio, hacé doble clic en **PMC**.
2. Se abre una ventana negra (la dejás ahí, no la cerrés) y en unos segundos
   se abre el navegador con la app.
3. Para cerrar la app: cerrás el navegador y después la ventana negra (clic
   en la X o Ctrl+C).

## Paso 5 — Cómo usar la app

Mirá la guía **`docs/guia_uso_app.pdf`** dentro de la carpeta `pmc-web`.
Tiene el paso a paso del ciclo mensual completo (qué subir, qué revisar, cómo
correr, cómo compartir resultados).

## Cuando salga una versión nueva

Juan te va a avisar. Para actualizarte:

1. Doble clic en **actualizar.cmd** (en la carpeta `pmc-web`).
2. Esperá a que termine (1-2 minutos).
3. Cerrá y volvé a abrir la app desde el icono "PMC".

## Si algo falla

Cada paso del instalador imprime un mensaje `[ERROR]` claro cuando algo sale
mal. **Sacale una foto a la ventana** y mandásela a Juan. Los problemas más
comunes:

- **"winget no está disponible"**: tu Windows es viejo o el administrador lo
  deshabilitó. Tenés que bajar Python 3.12 e instalarlo manualmente de
  [python.org](https://www.python.org/downloads/), tildando "Add Python to PATH".
- **"Fallo la instalación de dependencias"**: a veces el firewall o el
  antivirus bloquean. Avisale a Juan con la foto del error.
- **"No se pudo crear el acceso directo"**: raro. Mientras tanto, abrí la app
  haciendo doble clic en `abrir_pmc.cmd` dentro de la carpeta `pmc-web`.

Cualquier otra cosa, Juan te ayuda. Los datos de tu `Modelo_PMC.xlsx` actual
no se tocan en ningún momento de la instalación.
