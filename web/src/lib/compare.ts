// Finds exactly which value is wrong, so a page can show "476.77, should be 429.09" and not a wall of JSON.

export type WrongValue = { place: string; said: string; right: string };

const ITEM_NAMES: Record<string, string> = {
  description: "name",
  hsn_code: "HSN code",
  quantity: "quantity",
  unit_price: "unit price",
  gst_rate: "GST rate",
  taxable_value: "taxable value",
};

export function plainValue(value: unknown): string {
  if (value === null || value === undefined || value === "") return "nothing";
  return typeof value === "object" ? JSON.stringify(value) : String(value);
}

// "5" and "5.00" are the same amount.
function isSame(said: unknown, right: unknown): boolean {
  const [a, b] = [plainValue(said), plainValue(right)];
  return a === b || (!Number.isNaN(Number(a)) && Number(a) === Number(b));
}

export function wrongValues(name: string, said: unknown, right: unknown): WrongValue[] {
  if (!Array.isArray(right)) {
    return isSame(said, right) ? [] : [{ place: name, said: plainValue(said), right: plainValue(right) }];
  }
  const saidItems = (Array.isArray(said) ? said : []) as Record<string, unknown>[];
  const rightItems = right as Record<string, unknown>[];
  const wrong: WrongValue[] = [];
  for (let index = 0; index < Math.max(saidItems.length, rightItems.length); index++) {
    const line = `Line ${index + 1}`;
    if (!saidItems[index] || !rightItems[index]) {
      const describe = (item?: Record<string, unknown>) => (item ? plainValue(item.description) : "no such line");
      wrong.push({ place: line, said: describe(saidItems[index]), right: describe(rightItems[index]) });
      continue;
    }
    for (const [key, itemName] of Object.entries(ITEM_NAMES)) {
      wrong.push(...wrongValues(`${line}, ${itemName}`, saidItems[index][key], rightItems[index][key]));
    }
  }
  return wrong;
}
