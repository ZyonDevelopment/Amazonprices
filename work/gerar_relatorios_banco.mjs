import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const root = path.resolve(".");
const outDir = path.join(root, "outputs");
const data = JSON.parse(await fs.readFile(path.join(root, "work", "dados_relatorios.json"), "utf8"));
const latestId = data.coleta.id;
const latestOffers = data.ofertas.filter((x) => x.coleta_id === latestId);

function dateValue(text) {
  if (!text) return null;
  const m = text.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})/);
  if (!m) return null;
  const days = Date.UTC(Number(m[1]), Number(m[2]) - 1, Number(m[3])) / 86400000 + 25569;
  return days + (Number(m[4]) * 3600 + Number(m[5]) * 60 + Number(m[6])) / 86400;
}

// Um único arquivo: histórico bruto e análise consolidada em abas separadas.
const wb = Workbook.create();
const raw = wb.worksheets.add("Preços Brutos");
raw.showGridLines = false;
const rawHeaders = ["COLETA", "DATA/HORA", "CÓDIGO", "EAN", "PRODUTO", "CATEGORIA", "LINHA", "PREÇO", "URL"];
raw.getRange("A1:I1").values = [rawHeaders];
const rawRows = data.ofertas.map((x) => [x.coleta_id, dateValue(x.coletado_em), x.codigo, Number(x.ean), x.nome, x.categoria, x.linha, x.preco, x.url_produto || ""]);
if (rawRows.length) raw.getRange(`A2:I${rawRows.length + 1}`).values = rawRows;
raw.getRange("A1:I1").format = { fill: "#1F4E78", font: { bold: true, color: "#FFFFFF" }, wrapText: true };
raw.getRange(`A1:I${rawRows.length + 1}`).format.font = { name: "Aptos", size: 10 };
raw.getRange(`B2:B${rawRows.length + 1}`).format.numberFormat = "dd/mm/yyyy hh:mm";
raw.getRange(`D2:D${rawRows.length + 1}`).format.numberFormat = "0";
raw.getRange(`H2:H${rawRows.length + 1}`).format.numberFormat = 'R$ #,##0.00';
const rawWidths = [10, 20, 11, 17, 45, 18, 14, 14, 55];
for (let i = 0; i < rawWidths.length; i += 1) raw.getRangeByIndexes(0, i, rawRows.length + 1, 1).format.columnWidth = rawWidths[i];
raw.freezePanes.freezeRows(1);
raw.freezePanes.freezeColumns(5);
if (rawRows.length) raw.tables.add(`A1:I${rawRows.length + 1}`, true, "HistoricoOfertas").style = "TableStyleMedium2";

// Consolidado: somente a coleta mais recente.
const s = wb.worksheets.add("Análise Consolidada");
const detail = wb.worksheets.add("Ofertas da Coleta");
s.showGridLines = false;
detail.showGridLines = false;

detail.getRange("A1:D1").values = [["CÓDIGO", "EAN", "PRODUTO", "PREÇO"]];
const ranges = new Map();
let excelRow = 2;
const detailRows = [];
for (const p of data.produtos) {
  const prices = latestOffers.filter((x) => x.codigo === p.codigo).map((x) => x.preco);
  const start = excelRow;
  for (const price of prices) {
    detailRows.push([p.codigo, Number(p.ean), p.nome, price]);
    excelRow += 1;
  }
  ranges.set(p.codigo, prices.length ? `'Ofertas da Coleta'!$D$${start}:$D$${excelRow - 1}` : null);
}
if (detailRows.length) detail.getRange(`A2:D${detailRows.length + 1}`).values = detailRows;
detail.getRange("A1:D1").format = { fill: "#1F4E78", font: { bold: true, color: "#FFFFFF" } };
detail.getRange(`D2:D${detailRows.length + 1}`).format.numberFormat = 'R$ #,##0.00';
detail.getRange(`B2:B${detailRows.length + 1}`).format.numberFormat = "0";
detail.getRange("A:A").format.columnWidth = 12;
detail.getRange("B:B").format.columnWidth = 18;
detail.getRange("C:C").format.columnWidth = 48;
detail.getRange("D:D").format.columnWidth = 16;
detail.freezePanes.freezeRows(1);
if (detailRows.length) detail.tables.add(`A1:D${detailRows.length + 1}`, true, "OfertasColetaAtual").style = "TableStyleMedium2";

s.mergeCells("A1:R1");
s.getRange("A1").values = [["ANÁLISE CONSOLIDADA DE VENDA"]];
s.getRange("A1:R1").format = { fill: "#163A5F", font: { bold: true, color: "#FFFFFF", size: 16 }, horizontalAlignment: "center", rowHeight: 30 };
s.mergeCells("A2:R2");
s.getRange("A2").values = [["Preço sugerido = maior valor entre média e moda. Quando não existe repetição, a média substitui a moda."]];
s.getRange("A2:R2").format = { fill: "#D9EAF7", font: { italic: true, color: "#274C67" }, rowHeight: 25 };
s.getRange("A3:B3").values = [["COLETA MAIS RECENTE", "DATA/HORA"]];
s.getRange("A4").values = [[latestId]];
s.getRange("B4").values = [[dateValue(data.coleta.finalizada_em || data.coleta.iniciada_em)]];
s.getRange("B4").format.numberFormat = "dd/mm/yyyy hh:mm";
s.getRange("A3:B3").format = { fill: "#5B9BD5", font: { bold: true, color: "#FFFFFF" } };

const headers = ["CÓDIGO", "EAN", "NOME", "CATEGORIA", "LINHA", "QTD", "COMPRA TOTAL", "CUSTO UNITÁRIO", "DATA COLETA", "QTD OFERTAS", "MÍNIMO", "MÁXIMO", "MÉDIA", "MODA", "PREÇO SUGERIDO", "LUCRO UNITÁRIO", "LUCRO TOTAL", "MARGEM %"];
s.getRange("A6:R6").values = [headers];
s.getRange("A6:R6").format = { fill: "#1F4E78", font: { bold: true, color: "#FFFFFF", size: 9 }, wrapText: true, horizontalAlignment: "center", rowHeight: 32 };

for (let i = 0; i < data.produtos.length; i += 1) {
  const p = data.produtos[i];
  const row = i + 7;
  s.getRange(`A${row}:G${row}`).values = [[p.codigo, Number(p.ean), p.nome, p.categoria, p.linha, p.qtd_compra, p.compra_total]];
  s.getRange(`I${row}`).values = [[dateValue(data.coleta.finalizada_em || data.coleta.iniciada_em)]];
  s.getRange(`H${row}`).formulas = [[`=ROUND(IFERROR(G${row}/F${row},0),2)`]];
  const range = ranges.get(p.codigo);
  if (range) {
    s.getRange(`J${row}`).formulas = [[`=COUNT(${range})`]];
    s.getRange(`K${row}`).formulas = [[`=MIN(${range})`]];
    s.getRange(`L${row}`).formulas = [[`=MAX(${range})`]];
    s.getRange(`M${row}`).formulas = [[`=ROUND(AVERAGE(${range}),2)`]];
    s.getRange(`N${row}`).formulas = [[`=ROUND(IFERROR(MODE.SNGL(${range}),M${row}),2)`]];
    s.getRange(`O${row}`).formulas = [[`=ROUND(MAX(M${row},N${row}),2)`]];
    s.getRange(`P${row}`).formulas = [[`=ROUND(O${row}-H${row},2)`]];
    s.getRange(`Q${row}`).formulas = [[`=ROUND(P${row}*F${row},2)`]];
    s.getRange(`R${row}`).formulas = [[`=IFERROR(P${row}/O${row},0)`]];
  } else {
    s.getRange(`J${row}:R${row}`).values = [[0, null, null, null, null, null, null, null, null]];
  }
}
const endRow = data.produtos.length + 6;
s.getRange(`O7:O${endRow}`).format.fill = "#FFF2CC";
s.getRange(`P7:R${endRow}`).format.fill = "#E2F0D9";
s.getRange(`R7:R${endRow}`).conditionalFormats.add("colorScale", { colors: ["#F8696B", "#FFEB84", "#63BE7B"], thresholds: ["min", "50%", "max"] });
s.tables.add(`A6:R${endRow}`, true, "AnaliseConsolidada").style = "TableStyleMedium2";
s.getRange(`B7:B${endRow}`).format.numberFormat = "0";
s.getRange(`G7:H${endRow}`).format.numberFormat = 'R$ #,##0.00';
s.getRange(`I7:I${endRow}`).format.numberFormat = "dd/mm/yyyy hh:mm";
s.getRange(`K7:Q${endRow}`).format.numberFormat = 'R$ #,##0.00';
s.getRange(`R7:R${endRow}`).format.numberFormat = "0.0%";
s.freezePanes.freezeRows(6);
s.freezePanes.freezeColumns(3);
const widths = [11, 17, 44, 18, 13, 8, 16, 16, 20, 12, 14, 14, 14, 14, 17, 16, 16, 14];
for (let i = 0; i < widths.length; i += 1) s.getRangeByIndexes(0, i, endRow, 1).format.columnWidth = widths[i];

const inspection = await wb.inspect({ kind: "table", sheetId: "Análise Consolidada", range: `A1:R${endRow}`, include: "values,formulas", tableMaxRows: endRow, tableMaxCols: 18 });
console.log(inspection.ndjson);
const errors = await wb.inspect({ kind: "match", searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A", options: { useRegex: true, maxResults: 100 }, summary: "formula errors" });
console.log(errors.ndjson);
const rawPreview = await wb.render({ sheetName: "Preços Brutos", range: `A1:I${rawRows.length + 1}`, scale: 1.1, format: "png" });
await fs.writeFile(path.join(root, "work", "precos_brutos_preview.png"), new Uint8Array(await rawPreview.arrayBuffer()));
const preview = await wb.render({ sheetName: "Análise Consolidada", range: `A1:R${endRow}`, scale: 1.1, format: "png" });
await fs.writeFile(path.join(root, "work", "analise_consolidada_preview.png"), new Uint8Array(await preview.arrayBuffer()));
const file = await SpreadsheetFile.exportXlsx(wb);
await file.save(path.join(outDir, "relatorio_precos_e_analise.xlsx"));
console.log("Relatórios gerados.");
