/** Everything the add-in does in the open workbook. The agent's requests arrive in `perform`. */

type Cell = string | number | boolean | null;
type Write = { address: string; cells: Cell[][]; number_format?: string };
type Case = { address: string; value: string | number | boolean }[];

const MAX_CELLS = 20_000; // Cells looked at in one read.
const MAX_LINES = 1_500; // Non-empty cells returned in one read.
const LINK_KEY = "re-financial-model-link";

/** The chat this workbook was connected to last. It gives no access. */
export type SavedLink = { chatId: string };

/** The workbook's file name. A new workbook that was never saved has none. */
export function workbookName(): string {
  const url = Office.context.document.url ?? "";
  const name = url.split(/[\\/]/).at(-1) ?? "";
  try {
    return decodeURIComponent(name) || "Unsaved workbook";
  } catch {
    return name; // A plain path with a % in it.
  }
}

export const readLink = () => Office.context.document.settings.get(LINK_KEY) as SavedLink | null;

/** Remember the chat inside the workbook. It is kept once the analyst saves the file. */
export function saveLink(link: SavedLink): Promise<void> {
  const { settings } = Office.context.document;
  settings.set(LINK_KEY, link);
  return new Promise((resolve, reject) =>
    settings.saveAsync((r) => (r.status === Office.AsyncResultStatus.Succeeded ? resolve() : reject(r.error))),
  );
}

export function splitAddress(address: string): { sheet: string; cells: string } {
  const at = address.lastIndexOf("!");
  if (at < 1 || at === address.length - 1) throw new Error(`"${address}" needs a sheet and cells, such as Summary!D5.`);
  const sheet = address.slice(0, at);
  return { sheet: /^'.*'$/.test(sheet) ? sheet.slice(1, -1).replaceAll("''", "'") : sheet, cells: address.slice(at + 1) };
}

export function columnName(index: number): string {
  let name = "";
  for (let n = index + 1; n > 0; n = Math.floor((n - 1) / 26)) name = String.fromCharCode(65 + ((n - 1) % 26)) + name;
  return name;
}

const isFormula = (value: unknown): value is string => typeof value === "string" && value.startsWith("=");

function rangeAt(context: Excel.RequestContext, address: string) {
  const { sheet, cells } = splitAddress(address);
  return context.workbook.worksheets.getItem(sheet).getRange(cells);
}

/** Fail with a clear message, before anything is changed, if a sheet is missing. */
async function requireSheets(context: Excel.RequestContext, addresses: string[], create = false) {
  const names = [...new Set(addresses.map((a) => splitAddress(a).sheet))];
  const sheets = names.map((name) => context.workbook.worksheets.getItemOrNullObject(name));
  await context.sync();
  const missing = names.filter((_, i) => sheets[i].isNullObject);
  if (missing.length && !create) throw new Error(`No sheet named ${missing.map((n) => `"${n}"`).join(", ")}.`);
  return missing;
}

async function recalculate(context: Excel.RequestContext, full = false) {
  const { application } = context.workbook;
  application.load("calculationMode");
  await context.sync();
  // "Automatic except tables" leaves the model's data tables stale, so it counts as manual here.
  if (full) application.calculate(Excel.CalculationType.full);
  else if (application.calculationMode !== Excel.CalculationMode.automatic)
    application.calculate(Excel.CalculationType.recalculate);
  await context.sync();
}

async function read(context: Excel.RequestContext, address: string): Promise<string> {
  const { sheet } = splitAddress(address);
  const range = rangeAt(context, address).getUsedRangeOrNullObject(true);
  range.load("rowIndex,columnIndex,rowCount,columnCount");
  await context.sync();
  if (range.isNullObject) return `${address}: all empty`;

  const rows = Math.max(1, Math.min(range.rowCount, Math.floor(MAX_CELLS / range.columnCount)));
  const part = range.getCell(0, 0).getResizedRange(rows - 1, range.columnCount - 1);
  part.load("values,text,formulas");
  await context.sync();

  const lines: string[] = [];
  let next = rows < range.rowCount ? range.rowIndex + rows : null;
  for (let r = 0; r < rows; r++) {
    if (lines.length >= MAX_LINES) {
      next = range.rowIndex + r;
      break;
    }
    for (let c = 0; c < range.columnCount; c++) {
      const [value, shown, formula] = [part.values[r][c], part.text[r][c], part.formulas[r][c]];
      if (value === "" && !isFormula(formula)) continue;
      const cell = `${columnName(range.columnIndex + c)}${range.rowIndex + r + 1}`;
      const display = shown !== String(value) ? ` [${shown}]` : "";
      lines.push(`${cell}: ${JSON.stringify(value)}${display}${isFormula(formula) ? `  ${formula}` : ""}`);
    }
  }
  if (next !== null) lines.push(`(More below. Read on from row ${next + 1}.)`);
  return `${sheet}\n${lines.join("\n")}`;
}

async function readAll(context: Excel.RequestContext, addresses: string[]) {
  const parts: string[] = [];
  for (const address of addresses) parts.push(await read(context, address));
  return parts.join("\n\n");
}

async function selection(context: Excel.RequestContext) {
  const selected = context.workbook.getSelectedRanges();
  selected.load("address");
  await context.sync();
  return selected.address;
}

async function overview(context: Excel.RequestContext, selected: string) {
  const { worksheets, names, application } = context.workbook;
  worksheets.load("items/name,items/visibility");
  names.load("items/name,items/formula,items/visible");
  application.load("calculationMode");
  await context.sync();
  const used = worksheets.items.map((sheet) => {
    sheet.protection.load("protected");
    const range = sheet.getUsedRangeOrNullObject(true);
    range.load("address");
    return range;
  });
  await context.sync();
  return {
    workbook: workbookName(),
    selected,
    calculation: application.calculationMode,
    sheets: worksheets.items.map((sheet, i) => ({
      name: sheet.name,
      used: used[i].isNullObject ? "empty" : splitAddress(used[i].address).cells,
      ...(sheet.visibility !== "Visible" && { hidden: true }),
      ...(sheet.protection.protected && { protected: true }),
    })),
    named_ranges: names.items.filter((n) => n.visible).map((n) => `${n.name} ${n.formula}`),
  };
}

async function find(context: Excel.RequestContext, text: string, sheetName?: string) {
  if (sheetName) await requireSheets(context, [`${sheetName}!A1`]);
  const { worksheets } = context.workbook;
  worksheets.load("items/name");
  await context.sync();
  const found = worksheets.items
    .filter((sheet) => !sheetName || sheet.name.toLowerCase() === sheetName.toLowerCase())
    .map((sheet) => {
      const areas = sheet.findAllOrNullObject(text, { completeMatch: false, matchCase: false });
      areas.load("address");
      return areas;
    });
  await context.sync();
  const addresses = found.filter((areas) => !areas.isNullObject).map((areas) => areas.address);
  return addresses.length ? addresses.join("\n") : `"${text}" isn't in the workbook.`;
}

async function write(
  context: Excel.RequestContext,
  args: { writes: Write[]; also_read?: string[]; replace_formulas?: boolean; create_sheets?: boolean },
) {
  const targets = args.writes.map((w) => w.address);
  const missing = await requireSheets(context, targets, args.create_sheets);
  const existing = (address: string) => !missing.includes(splitAddress(address).sheet);
  await requireSheets(context, (args.also_read ?? []).filter(existing));

  // Check every write before making any.
  const checks = args.writes.map((w) => {
    if (!existing(w.address)) return null;
    const range = rangeAt(context, w.address);
    range.load("rowCount,columnCount,rowIndex,columnIndex,formulas");
    return range;
  });
  await context.sync();
  const overwritten: string[] = [];
  args.writes.forEach((w, i) => {
    const range = checks[i];
    const width = w.cells[0]?.length ?? 0;
    if (!width || w.cells.some((row) => row.length !== width)) throw new Error(`${w.address}: the rows of cells differ in length.`);
    if (!range) return;
    if (w.cells.length !== range.rowCount || width !== range.columnCount) {
      throw new Error(
        `${w.address} is ${range.rowCount} by ${range.columnCount}, but the cells are ${w.cells.length} by ${width}. Nothing was written.`,
      );
    }
    w.cells.forEach((row, r) =>
      row.forEach((cell, c) => {
        if (cell !== null && !isFormula(cell) && isFormula(range.formulas[r][c])) {
          const at = `${columnName(range.columnIndex + c)}${range.rowIndex + r + 1}`;
          overwritten.push(`${splitAddress(w.address).sheet}!${at}  ${range.formulas[r][c]}`);
        }
      }),
    );
  });
  if (overwritten.length && !args.replace_formulas) {
    const more = overwritten.length > 20 ? `\nand ${overwritten.length - 20} more` : "";
    throw new Error(`Nothing was written. These cells hold formulas:\n${overwritten.slice(0, 20).join("\n")}${more}`);
  }

  for (const name of missing) context.workbook.worksheets.add(name);
  for (const w of args.writes) {
    const range = rangeAt(context, w.address);
    // Excel leaves a cell alone when its entry is null.
    if (w.number_format) range.numberFormat = w.cells.map((row) => row.map(() => w.number_format!));
    range.formulas = w.cells;
  }
  await context.sync();
}

async function whatIf(context: Excel.RequestContext, cases: Case[], outputs: string[]) {
  const inputs = [...new Set(cases.flat().map((input) => input.address))];
  await requireSheets(context, [...inputs, ...outputs]);
  const cells = inputs.map((address) => {
    const range = rangeAt(context, address);
    range.load("formulas,cellCount");
    return range;
  });
  await context.sync();
  const several = cells.findIndex((range) => range.cellCount !== 1);
  if (several >= 0) throw new Error(`${inputs[several]} must be one cell.`);
  const before = cells.map((range) => range.formulas);

  const results = [`Now:\n${await readAll(context, outputs)}`];
  try {
    for (const inputsOfCase of cases) {
      cells.forEach((range, i) => (range.formulas = before[i]));
      for (const { address, value } of inputsOfCase) rangeAt(context, address).formulas = [[value]];
      await context.sync();
      await recalculate(context);
      const label = inputsOfCase.map(({ address, value }) => `${address} = ${value}`).join(", ");
      results.push(`${label}:\n${await readAll(context, outputs)}`);
    }
  } finally {
    cells.forEach((range, i) => (range.formulas = before[i]));
    await context.sync();
    await recalculate(context);
  }
  cells.forEach((range) => range.load("formulas"));
  await context.sync();
  const changed = inputs.filter((_, i) => cells[i].formulas[0][0] !== before[i][0][0]);
  if (changed.length) throw new Error(`These inputs did not go back to their original values: ${changed.join(", ")}`);
  return `${results.join("\n\n")}\n\nThe original inputs are back in place.`;
}

async function checkErrors(context: Excel.RequestContext) {
  await recalculate(context, true);
  const { worksheets } = context.workbook;
  worksheets.load("items/name");
  await context.sync();
  const found = worksheets.items.map((sheet) => {
    const areas = sheet
      .getRange()
      .getSpecialCellsOrNullObject(Excel.SpecialCellType.formulas, Excel.SpecialCellValueType.errors);
    areas.load("address,cellCount");
    return areas;
  });
  await context.sync();
  const errors = found.filter((a) => !a.isNullObject).map((a) => `${a.cellCount} in ${a.address}`);
  return errors.length ? `Formulas that show an error:\n${errors.join("\n")}` : "No formula shows an error.";
}

const messageOf = (error: unknown) => (error instanceof Error ? error.message : String(error));

/** Carry out one request from the agent. */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export async function perform(action: string, args: any, deadline: number): Promise<unknown> {
  const run = <T,>(batch: (context: Excel.RequestContext) => Promise<T>, options: Excel.RunOptions = {}) =>
    // Wait while the analyst is typing in a cell, but never act after the agent has given up.
    Excel.run({ delayForCellEdit: true, ...options }, async (context) => {
      if (Date.now() > deadline) throw new Error("Too late");
      return batch(context);
    });
  switch (action) {
    case "selection":
      return run(selection);
    case "overview": {
      const selected = await run(selection).catch(() => "a chart or shape, not cells");
      return run((context) => overview(context, selected));
    }
    case "read":
      return run(async (context) => {
        await requireSheets(context, [args.address]);
        return read(context, args.address);
      });
    case "find":
      return run((context) => find(context, args.text, args.sheet));
    case "write":
      // One write is one step in Excel's Undo.
      try {
        await run((context) => write(context, args), { mergeUndoGroup: true });
      } catch (error) {
        if ((error as { code?: string }).code !== "UndoNotSupported") throw error;
        await run((context) => write(context, args));
      }
      try {
        return await run(async (context) => {
          await recalculate(context);
          return `Written. The cells now show:\n${await readAll(context, [
            ...args.writes.map((w: Write) => w.address),
            ...(args.also_read ?? []),
          ])}`;
        });
      } catch (error) {
        throw new Error(`The cells were written, but reading them back failed: ${messageOf(error)}`);
      }
    case "what_if":
      return run((context) => whatIf(context, args.cases, args.outputs));
    case "check_errors":
      return run(checkErrors);
    default:
      throw new Error(`This version of the add-in can't do "${action}". Reopen the panel to update it.`);
  }
}

const show = (value: unknown) => (value === "" || value === undefined ? "empty" : JSON.stringify(value));

/** Report cells that the analyst changes, but not the agent's own writes. Returns a function that stops it. */
export async function watchChanges(onChange: (change: string) => void): Promise<() => void> {
  const handler = await Excel.run(async (context) => {
    const added = context.workbook.worksheets.onChanged.add(async (event) => {
      if (event.triggerSource === "ThisLocalAddin") return;
      const sheet = await Excel.run({ delayForCellEdit: true }, async (inner) => {
        const found = inner.workbook.worksheets.getItemOrNullObject(event.worksheetId);
        found.load("name");
        await inner.sync();
        return found.isNullObject ? "A deleted sheet" : found.name;
      });
      const what =
        event.changeType !== "RangeEdited"
          ? ` ${event.changeType}`
          : event.details
            ? `: ${show(event.details.valueBefore)} to ${show(event.details.valueAfter)}`
            : " edited";
      onChange(`${sheet}!${event.address}${what}`.slice(0, 500));
    });
    await context.sync();
    return added;
  });
  return () =>
    void Excel.run(handler.context, async (context) => {
      handler.remove();
      await context.sync();
    }).catch(() => undefined);
}
