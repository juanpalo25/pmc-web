// Runner del motor Calculo_PMC.js. Caja negra hasta la Fase 5.
//
// Uso:
//   node run_engine.js <ruta_input.json> <ruta_output.json>
//
// El input tiene la forma exacta que arma Actualizar_PMC.ps1 (cada hoja = array de filas,
// Historial = [Mes, Local, SKU, Unidades, Facturacion]). El output es el objeto que devuelve
// calculate(input), sin modificaciones.

const fs = require('fs');
const path = require('path');
const calculate = require('./Calculo_PMC.js');

function main() {
    const [, , inputPath, outputPath] = process.argv;
    if (!inputPath || !outputPath) {
        console.error('Uso: node run_engine.js <input.json> <output.json>');
        process.exit(1);
    }
    const t = Date.now();
    const input = JSON.parse(fs.readFileSync(inputPath, 'utf8'));
    const result = calculate(input);
    fs.writeFileSync(outputPath, JSON.stringify(result));
    const bloques = Object.fromEntries(
        Object.entries(result)
            .filter(([, v]) => Array.isArray(v))
            .map(([k, v]) => [k, v.length])
    );
    console.log(JSON.stringify({
        ok: true,
        ms: Date.now() - t,
        output: path.resolve(outputPath),
        bloques
    }));
}

main();
