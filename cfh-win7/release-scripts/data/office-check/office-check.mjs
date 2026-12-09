import { readFile } from "node:fs/promises";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const [desktop, inputPath, outputPath] = process.argv.slice(2);
const entry = resolve(desktop, "resources/app.asar.unpacked/dsh/node_modules/@deepseek-ai/libreoffice-kit/lib/index.js");
const { createConverterFactory } = await import(pathToFileURL(entry));
const factory = await createConverterFactory({ timeoutMs: 60000 });
try {
    const converter = await factory.create();
    const result = await converter.render({ inputPath, outputPath });
    const bytes = await readFile(outputPath);
    if (bytes.subarray(0, 5).toString() !== "%PDF-" || !bytes.subarray(-1024).includes("%%EOF") || !(result.pageCount >= 1)) {
        throw new Error("转换器未生成完整的 PDF 页面");
    }
    console.log(JSON.stringify({ backend: result.backend, pages: result.pageCount, bytes: bytes.length }));
} finally {
    await factory.dispose();
}
