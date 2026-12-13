// Build a DFS-loadable BBC BASIC II tokenized B+ 128 loader.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const jsbeeb = path.join(root, "generated-artifacts/jsbeeb");
const outputDir = path.resolve(
    process.argv[2] || path.join(root, "generated-artifacts/bplus128-base-disks"),
);
const relativeSource = "src/master128/bplus128_asset_loader.bas";

if (!fs.existsSync(path.join(jsbeeb, "src/basic-tokenise.js"))) {
    throw new Error("jsbeeb sources are required to tokenize the B+ BASIC II loader");
}

process.chdir(jsbeeb);
const { create } = await import(pathToFileURL(path.join(jsbeeb, "src/basic-tokenise.js")));
const tokenizer = await create();
process.chdir(root);

const source = fs.readFileSync(path.join(root, relativeSource), "utf8")
    .replace(/\r\n/g, "\n")
    .split("\n")
    .filter((line) => line.trim() !== "")
    .map((line) => line.replace(/^\s+(?=\d)/, ""));
const data = Buffer.from(tokenizer.tokenise(source.join("\n")), "latin1");
const target = path.join(outputDir, "LOADER");
fs.mkdirSync(path.dirname(target), { recursive: true });
fs.writeFileSync(target, data);
console.log(`bplus128: tokenized ${source.length} BASIC lines (${data.length} bytes)`);
