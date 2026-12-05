// Real production BASIC/MOS/DFS handoff, followed by the complete native game.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { execFileSync } from "node:child_process";

const [checkout = "generated-artifacts/jsbeeb", directory = "generated-artifacts/mode2-test"] = process.argv.slice(2);
const { TestMachine } = await import(pathToFileURL(path.resolve(checkout, "src/test-machine.js")));
execFileSync("uv", ["run", "--extra", "test", "python", "-m", "tools.build_master128_mode2_package",
    "--directory", directory]);
for (const language of ["english", "spanish"]) {
    const folder = path.join(directory, language);
    const read = name => fs.readFileSync(path.join(folder, name));
    const symbols = Object.fromEntries(read("runner.lbl").toString().split("\n")
        .filter(line => line.startsWith("al ")).map(line => {
            const fields = line.trim().split(/\s+/);
            return [fields[2].replace(/^\./, ""), parseInt(fields[1], 16)];
        }));
    const machine = new TestMachine("Master");
    await machine.initialise();
    machine.startCapture();
    await machine.runUntilInput();
    machine.loadDiscData(read("bundle.ssd"));
    await machine.loadBasic(read("LOADER.bas").toString().split("\n").map(line => line.trimStart()).join("\n"));
    await machine.type("RUN");
    await machine.runUntilInput(10);
    const stop = machine.processor.debugInstruction.add(pc => pc === 0x0e00);
    await machine.type("M2");
    try {
        // The byte-verifying BASIC loader is deliberately slow at real 2 MHz.
        if (machine.processor.pc !== 0x0e00) await machine.runUntilAddress(0x0e00, 1800);
    } catch (error) {
        console.error(language, machine.drainText({raw: true}));
        throw error;
    }
    stop.remove();
    assert.match(machine.drainText({raw: true}), /Starting DAADRUN/);
    const memory = (address, length) => Buffer.from(
        Array.from({length}, (_, i) => machine.readbyte(address + i)));
    fs.writeFileSync(path.join(folder, "MAP.bin"), memory(0x7300, 128));
    for (let bank = 4; bank <= 7; ++bank)
        fs.writeFileSync(path.join(folder, `BANK${bank}.bin`), Buffer.from(machine.processor.romBank(bank)));
    const priorIrq = memory(0x204, 2);
    const priorSystemAcr = machine.readbyte(0xfe4b);
    const start = machine.elapsedCycles;
    await machine.runUntilInput(120);
    const transcript = machine.drainText({raw: true});
    assert.match(transcript, /MODE 1 RESTORED\. MODE 2 TEST PASSED\./);
    assert.equal(machine.readbyte(symbols.flags + 90), 1);
    assert.equal(machine.readbyte(symbols.raster_split_installed), 0);
    assert.equal(machine.readbyte(symbols.raster_split_active), 0);
    assert.equal(machine.readbyte(0xfe4b), priorSystemAcr);
    assert.deepEqual(memory(0x204, 2), priorIrq);
    fs.writeFileSync(path.join(folder, "real-rom-result.json"), JSON.stringify({
        language, cycles: machine.elapsedCycles - start, transcript,
        split_active: 0, irq_restored: true, system_via_acr_unchanged: true,
    }, null, 2) + "\n");
    console.log(`PASS ${language}: production load, native MODE 2/XMES/PAUSE/MODE 1 return and IRQ cleanup`);
}
