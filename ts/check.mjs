import { hundredths } from "./decimal.js";
import { readFileSync } from "node:fs";

const area = process.argv[2];
if (!/^[a-z][a-z0-9_]*$/.test(area)) throw new Error("Expected a calculator area");
const { calculate, parseInvoice } = await import(`../areas/${area}/calculator.js`);
const rules = JSON.parse(readFileSync(`areas/${area}/rules.json`, "utf8"));
export function reply(text) {
    const input = parseInvoice ? parseInvoice(text) : JSON.parse(text, (key, value, context) => {
        if (!["tax_year_start", "price_pounds", "adjusted_net_income_pounds"].includes(key)) return value;
        if (typeof value !== "number") throw new TypeError("Expected a JSON number");
        // The token still has every digit even when the parsed Number has lost pence.
        if (key === "price_pounds") return context.source;
        const pence = hundredths(context.source);
        if (pence % 100n !== 0n) throw new RangeError("Expected a whole number");
        return key === "tax_year_start" ? Number(pence / 100n) : context.source;
    });
    const { provision, ...reply } = calculate(rules, input);
    return JSON.stringify(reply, (_, value) => typeof value === "bigint" ? JSON.rawJSON(String(value)) : value);
}

if (import.meta.main) console.log(reply(readFileSync(0, "utf8")));
