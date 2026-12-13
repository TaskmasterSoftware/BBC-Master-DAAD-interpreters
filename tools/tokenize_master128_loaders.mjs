// Build DFS-loadable tokenized BASIC programs with jsbeeb's Master BASIC ROM.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const jsbeeb = path.join(root, "generated-artifacts/jsbeeb");
const outputDir = path.resolve(process.argv[2] || path.join(root, "generated-artifacts/master128-base-disks"));
const loaders = [
    ["v2plus", "src/master128/master128_asset_loader.bas"],
    ["v3text", "src/master128/master128_v3_text_loader.bas"],
    ["v3raster", "src/master128/master128_v3_raster_loader.bas"],
];

if (!fs.existsSync(path.join(jsbeeb, "src/basic-tokenise.js"))) {
    throw new Error("jsbeeb sources are required to tokenize the Master BASIC loaders");
}

process.chdir(jsbeeb);
const { create } = await import(pathToFileURL(path.join(jsbeeb, "src/basic-tokenise.js")));
const tokenizer = await create();
process.chdir(root);

for (const [profile, relativeSource] of loaders) {
    const source = fs.readFileSync(path.join(root, relativeSource), "utf8")
        .replace(/\r\n/g, "\n")
        .split("\n")
        .filter((line) => line.trim() !== "")
        .map((line) => line.replace(/^\s+(?=\d)/, ""));
    const data = Buffer.from(tokenizer.tokenise(source.join("\n")), "latin1");
    const target = path.join(outputDir, "loaders", profile, "LOADER");
    fs.mkdirSync(path.dirname(target), { recursive: true });
    fs.writeFileSync(target, data);
    console.log(`${profile}: tokenized ${source.length} BASIC lines (${data.length} bytes)`);
}
