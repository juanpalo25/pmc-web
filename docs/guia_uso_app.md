# Guía de uso — PMC Web

Esta es la nueva versión del Plan Mensual de Compras. Reemplaza el archivo
`Modelo_PMC.xlsx` que venís completando a mano cada semana.

## ¿Qué hace?

Lo mismo que el Excel actual, pero:
- **Sin pegar datos a mano**. Vos seguís subiendo los mismos exportes del sistema,
  pero ahora a una carpeta compartida. La app los lee sola.
- **Trabajo compartido**. Las tres computadoras (Juan, su compañero y vos) ven la
  misma información. Si Juan cambia los meses de cobertura de un rubro, en tu
  computadora aparece el cambio la próxima vez que abrís la app.
- **Historial**. Cada archivo subido queda guardado, cada cambio de parámetro
  queda registrado con usuario y fecha. Siempre podés volver atrás.
- **Escenarios**. Podés probar "¿qué pasa si bajo los meses de cobertura?" sin
  tocar la corrida oficial.

El cálculo final (las 474 líneas de PMC, las alertas, los prioritarios) es el
mismo que te daba el Excel. Está verificado línea por línea.

## Cómo abrir la app

> Mientras no esté el instalador, Juan la abre en su computadora. Cuando quieras
> verla, abrís el navegador en la dirección que te pase. Más adelante vas a tener
> un icono en el escritorio que la abre sola.

Cuando esté el icono (Fase 4):
1. Doble clic en **PMC** en el escritorio.
2. Se abre una ventana negra y al segundo el navegador con la app.
3. Para cerrarla, cerrás el navegador y después la ventana negra.

## Ciclo semanal / mensual — paso a paso

### 1. Subir los archivos del sistema

Entrás a la carpeta compartida (acceso directo "PMC" en tu OneDrive) y dejás los
archivos del sistema en la subcarpeta **Entrada**.

El nombre del archivo tiene que ser exactamente:

```
<Tipo> AAAA-MM-DD.xls   (o .xlsx)
```

Por ejemplo:
- `Stock PMC 2026-12-14.xls`
- `Emitidos vs Entregado PMC 2026-12-14.xls`
- `Ventas PMC 2026-12-14.xlsx`

La lista completa de tipos está en el archivo `GUIA_NOMBRES_ARCHIVOS.md` que se
abre con el bloc de notas. Si ponés un nombre mal, la app te avisa y te dice por qué.

**Reglas importantes:**
- **Nunca borres ni muevas** los archivos que ya están. Son el historial del sistema.
- Si te equivocaste con un archivo, subí uno nuevo. Si la fecha es la misma,
  agregá `v2` al final antes de la extensión: `Stock PMC 2026-12-14 v2.xls`.
- Los archivos con otros nombres (como `Ventas Detalle ShopGallery`) se ignoran
  silenciosamente.

### 2. Actualizar la base

Abrís la app y entrás a la pantalla **Cargas** (izquierda).

Tocás el botón **🔄 Actualizar**. En unos segundos aparece un resumen:

> "Procesados: 3 · Rechazados por nombre: 0 · Eventos aplicados: 0"

La tabla de abajo muestra qué archivos procesó cada equipo, con la fecha, el tipo
y si quedó OK o con error.

Si algún archivo quedó con error, se despliega un cuadro gris con el motivo
(ejemplo: "La hoja Ventas no tiene las 33 columnas esperadas"). Revisás ese
archivo y lo volvés a subir con versión `v2`.

### 3. Revisar la calidad de los datos

Vas a la pantalla **Calidad de datos**. Son cuatro listas:

- **SKU sin costo**: productos que están activos pero no tienen precio de costo.
  Si estos SKU son los que tenías pensado reponer, cargá el costo en el sistema
  y volvés a subir el `Bod - Stock por estado`.
- **OC no informadas**: órdenes de compra que no vinieron en el último exporte
  de "Emitidos" dentro de la ventana de 2 meses. **Probablemente estén anuladas**
  pero conviene confirmar. Mientras estén en este listado, el motor no las
  cuenta como cobertura.
- **OC "confirmar" sin fecha**: órdenes marcadas "Confirmar antes de contar" que
  todavía no tienen fecha reestimada. El motor las ignora. Si querés que las
  cuente, cargás la fecha en la pantalla **Parámetros** (sección avanzada; hoy
  se hace con un toggle en Escenarios).
- **Familias FMG sin SKU asignados**: los códigos X del archivo FMG que todavía
  no tienen productos asignados. Ver siguiente paso.

Cada lista tiene un botón "Descargar CSV" para abrir en Excel si querés analizar
más fino.

### 4. (Si aplica) Asignar SKU a las familias FMG

Si en el paso anterior viste familias sin SKU, entrás a la pantalla **Familias FMG**.

Elegís una familia (ej. "AUTOS HOTWHEELS") en el selector. La app te muestra una
tabla con productos candidatos del maestro, ordenados por un **score** que combina:
- Coincidencia de marca con el nombre de la familia (peso alto).
- Palabras de la descripción que aparecen en el nombre de la familia (peso medio).

En la columna **Asignar**, marcás con un tilde los SKU que querés incluir en
esa familia. Tocás **✅ Confirmar selección**. Listo: cuando la app corra el
PMC, el mínimo que informa Sole para esa familia se reparte entre los SKU que
elegiste, según cuánto se vendió cada uno en los últimos 3 meses.

Una vez confirmada una familia, no hace falta volver salvo que entre un
producto nuevo o quieras cambiar el reparto.

### 5. (Si aplica) Ajustar parámetros

Vas a la pantalla **Parámetros**. Está dividida en seis tabs:

- **Cobertura**: meses de cobertura por rubro × proveedor (sobreescribe el
  default del rubro). Útil cuando un proveedor tiene lead time distinto.
- **Proveedores**: cambiás el plazo de entrega (en días hábiles) y la forma de
  pago para un proveedor. La app convierte los hábiles a corridos al armar la
  corrida.
- **Presupuesto**: tope mensual por rubro que te pasa Administración. La app
  avisa en la corrida si el PMC sugerido lo supera.
- **Esenciales**: SKU con mínimo de góndola obligatorio.
- **FMG mínimos (SKU)**: cambiás el mínimo de un SKU puntual (antes de que
  llegue el archivo oficial de "Niveles FMG").
- **Marcas sin reposición**: marcás una marca para que no la cuente el motor.

Cada cambio que hacés queda en un archivo chico dentro de `PMC/Config/cambios/`.
La próxima vez que Juan y el compañero abran su app, el cambio aparece también
en sus computadoras. Si dos personas tocan la misma cosa, gana la última.

### 6. Correr el PMC

Vas a la pantalla **Corridas**. Dejás los campos vacíos (usa Mes PMC y Corte de
la configuración actual) y tocás **🚀 Correr PMC**.

Toma 3-4 segundos. Aparece un mensaje:

> "Corrida OK #5. Bloques: 51.000 filas."

La tabla de abajo muestra el historial de corridas. Podés marcar una como
**⭐ Referencia** para después comparar escenarios contra esa corrida.

### 7. Ver los resultados

Entrás a **Resultados**. Elegís la corrida recién hecha en el selector de arriba.

Arriba ves tres números grandes: líneas PMC, monto total, unidades totales.

Abajo hay un tab por cada bloque del motor:
- **PMC** — las 474 líneas de órdenes sugeridas (lo más importante).
- **DetalleOC** — una línea por SKU que entra en cada OC.
- **AjustePMC** — comparación contra Presupuesto.
- **Prioritarios** — los FMG y Esenciales con faltante.
- **Alertas** — avisos del motor (precios inconsistentes, OC a confirmar, etc.).
- **BajaRotacion** — SKU con stock pero sin movimiento.
- Y seis más (Despachos, Ingresos, Excedentes, etc.).

En cada tab hay filtros arriba (por rubro, local, proveedor según corresponda).
Y un botón para descargar ese bloque como CSV.

### 8. (Opcional) Probar escenarios

Si querés medir "¿qué pasa si…?", entrás a **Escenarios**. Tenés dos palancas:

- **Sobrescribir meses de cobertura (todos los rubros)**: por ejemplo bajar a 1
  mes en vez de 2. La corrida se arma con ese valor y el resto queda igual.
- **OC "Confirmar": contar como no-confirmar**: le dice al motor que cuente las
  OC con flag "Confirmar antes de contar" como si estuvieran firmes.

Le podés poner una **nota** (ej. "Prueba cobertura 1 mes") y tocás **Correr
escenario**. Esa corrida queda guardada con la nota. Si antes marcaste una
Referencia, abajo aparece una comparación: cuánto más o menos vas a comprar en
pesos y en unidades.

### 9. Compartir los resultados

Entrás a **Export**. Elegís la corrida y tocás **Generar .xlsx**. Se arma un
archivo Excel con una hoja por bloque, con el mismo formato que las hojas de
salida del `Modelo_PMC.xlsx`. Lo descargás y lo mandás por mail como siempre.

## Glosario rápido de pantallas

| Pantalla | Para qué |
|---|---|
| **Inicio** | Resumen del estado. Lo que te importa de un vistazo. |
| **Cargas** | Procesar archivos nuevos de la carpeta compartida. |
| **Calidad** | Lo que hay que revisar antes de una corrida confiable. |
| **Parámetros** | Cambiar cobertura, plazos, presupuesto, esenciales, etc. |
| **Historial** | Ver qué cambió, quién lo cambió y cuándo. |
| **Corridas** | Lanzar PMC. Marcar Referencia. Comparar dos corridas. |
| **Resultados** | Tabla de cada bloque. Filtrar y descargar CSV. |
| **Escenarios** | Probar cambios sin tocar la corrida oficial. |
| **Familias FMG** | Asignar SKU a los códigos X del archivo FMG. |
| **Export** | Descargar la corrida como `.xlsx`. |

## Si algo sale mal

- **Un archivo no se procesó**: revisá el mensaje en la pantalla **Cargas**. Lo
  más común es un error en el nombre. Volvés a subir con versión `v2`.
- **Faltan cosas en la Calidad**: puede ser que todavía no procesaste todos los
  archivos del mes. Volvé a tocar **Actualizar**.
- **La corrida da raro**: entrá a **Resultados** → tab **Alertas**. Ahí el motor
  dice qué no pudo resolver.
- **La app no abre**: avisale a Juan. Mientras tanto el ciclo mensual anterior
  queda guardado, no se pierde nada.

## Lo que todavía no está automatizado

Estos tres puntos siguen manuales mientras se completan las muestras:

- **Niveles FMG** (los mínimos que informa Sole): hasta tener el archivo de
  Sole en el formato definitivo, los mínimos se cargan a mano en la pantalla
  Parámetros → FMG mínimos (SKU).
- **Plazos de Pago** (el histórico que tiene Juan): mismo caso. Cargá el
  override en Parámetros → Proveedores.
- **Presupuesto**: lo mismo. Si Administración todavía no manda el archivo con
  el formato acordado, podés cargar el monto por rubro directamente en
  Parámetros → Presupuesto.

Cuando los tres archivos lleguen con el formato acordado, se dejan en la carpeta
Entrada y la app los toma sola.
