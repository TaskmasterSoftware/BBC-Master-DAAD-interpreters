// Real BBC BASIC/MOS/DFS checks; no loader procedures or MOS calls are stubbed.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { execFileSync } from "node:child_process";

const [checkout = "generated-artifacts/jsbeeb", directory = "generated-artifacts/xmes-rom"] = process.argv.slice(2);
const { TestMachine } = await import(pathToFileURL(path.resolve(checkout, "src/test-machine.js")));
execFileSync("uv", ["run", "--extra", "test", "python", "-m",
    "tools.build_master128_xmes_package", "--probe-dir", directory]);
const fixtures = JSON.parse(fs.readFileSync(path.join(directory, "manifest.json")));
const results = [];
for (const fixture of fixtures) {
    const read = (name) => fs.readFileSync(path.join(directory, fixture.name, name));
    const machine = new TestMachine("Master");
    await machine.initialise();
    machine.startCapture();
    await machine.runUntilInput();
    for (let bank = 4; bank <= 7; ++bank) machine.processor.romBank(bank).fill(0xa5);
    machine.loadDiscData(read("bundle.ssd"));
    await machine.loadBasic(read("LOADER.bas").toString().split("\n").map(line => line.trimStart()).join("\n"));
    await machine.type("RUN");
    await machine.runUntilInput(10);
    assert.match(machine.drainText(), /Game name/);
    const stop = machine.processor.debugInstruction.add(pc => pc === 0x0e00);
    await machine.type("CHECK");
    const preflightError = ["empty", "capacity"].includes(fixture.name);
    let transcript;
    if (preflightError) {
        await machine.runUntilInput(30);
        transcript = machine.drainText({ raw: true });
        assert.ok(transcript.includes(fixture.expected_error), transcript);
        assert.notEqual(machine.processor.pc, 0x0e00);
        for (let bank = 4; bank <= 7; ++bank) {
            assert.ok(machine.processor.romBank(bank).every(byte => byte === 0xa5));
        }
        stop.remove();
    } else {
        try {
            if (machine.processor.pc !== 0x0e00) await machine.runUntilAddress(0x0e00, 120);
        } catch (error) {
            console.error(fixture.name, machine.drainText({ raw: true }));
            throw error;
        }
        stop.remove();
        transcript = machine.drainText({ raw: true });
        assert.match(transcript, /Starting DAADRUN/);
        const memory = (address, length) => Buffer.from(
            Array.from({ length }, (_, i) => machine.readbyte(address + i)));
        const mapping = memory(0x7300, 63);
        const expectedBanks = Object.fromEntries(
            [4, 5, 6, 7].map(bank => [bank, Buffer.alloc(16384, 0xa5)]));
        const available = [4, 5, 6, 7].filter(bank => !(fixture.live_mask & (1 << (bank - 4))));
        const records = [];
        let destination = 0;
        for (const asset of fixture.assets) {
            const bytes = read(asset);
            let position = 0;
            while (position < bytes.length) {
                const bank = available[Math.floor(destination / 16384)];
                const offset = destination % 16384;
                const size = Math.min(16384 - offset, bytes.length - position);
                bytes.copy(expectedBanks[bank], offset, position, position + size);
                records.push([destination, bank, offset, size]);
                position += size;
                destination += size;
            }
        }
        assert.equal(mapping[0], records.length);
        assert.equal(mapping.readUInt16LE(1), read("CHECKDB").length);
        records.forEach((record, i) => {
            const start = 3 + 7 * i;
            assert.deepEqual([
                mapping.readUInt16LE(start), mapping[start + 2],
                mapping.readUInt16LE(start + 3), mapping.readUInt16LE(start + 5),
            ], record);
        });
        const hasGraphics = fixture.assets.includes("CHECKGR");
        const hasMessages = fixture.assets.includes("CHECKXM");
        assert.equal(machine.readbyte(0x7342), Number(hasGraphics) | (hasMessages ? 2 : 0));
        let footer = 3 + 7 * records.length;
        for (const asset of ["CHECKGR", "CHECKXM"]) {
            if (fixture.assets.includes(asset)) {
                assert.equal(mapping.readUInt16LE(footer), read(asset).length);
                footer += 2;
            }
        }
        for (let bank = 4; bank <= 7; ++bank) {
            assert.deepEqual(Buffer.from(machine.processor.romBank(bank)), expectedBanks[bank]);
        }
        assert.deepEqual(memory(0x7800, 2048), read("FONT"));
        const labels = read("runner.lbl").toString().split("\n");
        const symbol = name => {
            const line = labels.find(line => line.trim().split(/\s+/).at(-1) === "." + name);
            assert.ok(line, `missing ${name} symbol`);
            return parseInt(line.trim().split(/\s+/)[1], 16);
        };
        if (fixture.name === "missing") {
            await machine.runUntilAddress(symbol("xmes_error"), 30);
        } else {
            const process = symbol("run_process_zero");
            const call = read("DAADRUN").indexOf(Buffer.from([0x20, process & 255, process >> 8]));
            assert.ok(call > 0 && call < 256);
            await machine.runUntilAddress(0x0e00 + call + 3, 60);
            assert.equal(machine.readbyte(symbol("flags") + 90), 1);
        }
        transcript += machine.drainText({ raw: true });
    }
    results.push({ name: fixture.name, status: "pass", cycles: machine.elapsedCycles,
        expected_error: fixture.expected_error, transcript });
    console.log(`PASS ${fixture.name}: ${machine.elapsedCycles} cycles`);
}
fs.writeFileSync(path.join(directory, "results.json"), JSON.stringify({
    scope: "Real BASIC, MOS, DFS and native runtime; headless video/audio, no split pixel assertions",
    jsbeeb_revision: execFileSync("git", ["-C", checkout, "rev-parse", "HEAD"], { encoding: "utf8" }).trim(),
    results,
}, null, 2) + "\n");
