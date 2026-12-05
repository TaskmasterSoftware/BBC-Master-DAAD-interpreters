// Optional real-ROM loader check. No MOS calls or BASIC procedures are stubbed.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { execFileSync } from "node:child_process";

const [checkout = "generated-artifacts/jsbeeb", directory = "generated-artifacts/raster-load"] = process.argv.slice(2);
const { TestMachine } = await import(pathToFileURL(path.resolve(checkout, "src/test-machine.js")));
const hash = (data) => createHash("sha256").update(data).digest("hex");
const read = (name) => fs.readFileSync(path.join(directory, name));
const machine = new TestMachine("Master");
await machine.initialise();
machine.startCapture();
await machine.runUntilInput();
// RAM is unused following this fresh boot. Sentinels expose stray writes.
for (let bank = 4; bank <= 7; ++bank) machine.processor.romBank(bank).fill(0xa5);
machine.loadDiscData(read("bundle.ssd"));
// Listings indent line numbers; the ROM tokeniser expects the number first.
await machine.loadBasic(read("LOADER.bas").toString().split("\n").map((line) => line.trimStart()).join("\n"));
await machine.type("RUN");
await machine.runUntilInput(10); // Production INPUT game name.
assert.match(machine.drainText(), /Game name/);
const stop = machine.processor.debugInstruction.add((pc) => pc === 0x0e00);
try {
    await machine.type("CHECK");
    if (machine.processor.pc !== 0x0e00) await machine.runUntilAddress(0x0e00, 1800);
} catch (error) {
    console.error(machine.drainText({ raw: true }));
    throw error;
}
stop.remove();
assert.equal(machine.processor.pc, 0x0e00);
const transcript = machine.drainText({ raw: true });
assert.match(transcript, /Starting DAADRUN/);
const memory = (address, length) => Buffer.from(Array.from({ length }, (_, i) => machine.readbyte(address + i)));
const banks = {};
for (let bank = 4; bank <= 7; ++bank) {
    banks[bank] = Buffer.from(machine.processor.romBank(bank)).toString("base64");
}
const capture = {
    emulator: {
        name: "jsbeeb", model: "Master", node: process.version,
        revision: execFileSync("git", ["-C", checkout, "rev-parse", "HEAD"], { encoding: "utf8" }).trim(),
        mos_sha256: hash(fs.readFileSync(path.join(checkout, "public/roms/master/mos3.20"))),
        cycles: machine.elapsedCycles,
        scope: "Real BASIC, MOS and DFS; fake video/audio; stopped before first DAADRUN instruction",
    },
    loader_sha256: hash(read("LOADER.bas")),
    map_hex: memory(0x7300, 61).toString("hex"),
    banks_base64: banks,
    font_sha256: hash(memory(0x7800, 2048)),
    runner_sha256: hash(memory(0x0e00, read("DAADRUN").length)),
    transcript,
};
fs.writeFileSync(path.join(directory, "capture.json"), JSON.stringify(capture, null, 2) + "\n");
console.log(`Captured production loader handoff after ${machine.elapsedCycles} cycles`);
