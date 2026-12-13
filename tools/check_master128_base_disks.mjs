// Boot generated DFS templates through the real Master MOS/DFS in jsbeeb.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [checkout = "generated-artifacts/jsbeeb",
    directory = "generated-artifacts/master128-base-disks"] = process.argv.slice(2);
const { TestMachine } = await import(pathToFileURL(path.resolve(checkout, "src/test-machine.js")));
const { addDfsFiles, readDfsCatalogue } = await import(
    pathToFileURL(path.resolve(checkout, "src/dfs-catalogue.js")));

const root = process.cwd();
process.chdir(path.resolve(checkout));
const { create } = await import(pathToFileURL(path.resolve("src/basic-tokenise.js")));
const tokenizer = await create();
process.chdir(root);
const tokenizedLoader = (filename) => {
    const source = fs.readFileSync(filename, "utf8").replace(/\r\n/g, "\n")
        .split("\n").filter((line) => line !== "")
        .map((line) => line.replace(/^\s+(?=\d)/, ""));
    return Buffer.from(tokenizer.tokenise(source.join("\n")), "latin1");
};
const profiles = [
    {
        name: "V2+",
        template: "BBC-Master-V2PLUS.ssd",
        loader: "src/master128/master128_asset_loader.bas",
        assets: [["TESTDB", Buffer.alloc(64, 0x44)], ["TESTGR", Buffer.from([0x42])]],
    },
    {
        name: "V3 text",
        template: "BBC-Master-V3.ssd",
        loader: "src/master128/master128_v3_text_loader.bas",
        assets: [["TESTDB", Buffer.alloc(64, 0x55)], ["FONT", Buffer.alloc(2048, 0x19)]],
    },
    {
        name: "V3 raster",
        template: "BBC-Master-V3.ssd",
        useTemplateLoader: true,
        assets: [["TESTDB", Buffer.alloc(64, 0x66)], ["FONT", Buffer.alloc(2048, 0x29)]],
    },
];

for (const profile of profiles) {
    const template = fs.readFileSync(path.join(directory, profile.template));
    const catalogue = readDfsCatalogue(template);
    assert.equal(catalogue.bootOption, 3, `${profile.name}: DFS EXEC boot option`);
    const loaderFiles = profile.useTemplateLoader ? [] : [{
            dir: "$", name: "LOADER", load: 0, exec: 0, locked: false,
            data: tokenizedLoader(profile.loader),
        }];
    const disk = addDfsFiles(template, [
        ...loaderFiles,
        {
            dir: "$", name: "DAADRUN", load: 0x0e00, exec: 0x0e00, locked: false,
            data: Buffer.from([0x60]), // RTS: stop the test at the interpreter entry.
        },
        ...profile.assets.map(([name, data]) => ({
            dir: "$", name, load: 0, exec: 0, locked: false, data,
        })),
    ]);

    const machine = new TestMachine("Master");
    await machine.initialise();
    machine.startCapture();
    await machine.runUntilInput();
    machine.drainText();
    machine.loadDiscData(disk);

    // A soft reset with SHIFT held models the user's SHIFT+BREAK action.
    machine.keyDown("ShiftLeft");
    machine.processor.setReset(true);
    await machine.runFor(10_000);
    machine.processor.setReset(false);
    try {
        await machine.runUntilAddress(0x0e00, 120);
    } catch (error) {
        console.error(profile.name, machine.drainText({ raw: true }));
        throw error;
    } finally {
        machine.keyUp("ShiftLeft");
    }
    const output = machine.drainText({ raw: true });
    assert.match(output, /Starting DAADRUN/, `${profile.name}: !BOOT did not run its loader`);
    if (profile.name === "V3 raster") {
        assert.match(output, /MASTER 128 DAAD V3 RASTER/,
            "V3 base SSD should boot the raster loader by default");
    }
    assert.doesNotMatch(output, /PROCdiscoverGames/,
        `${profile.name}: BASIC source listing leaked through boot`);
    console.log(`${profile.name}: SHIFT+BREAK boot reached DAADRUN at &0E00`);
}
