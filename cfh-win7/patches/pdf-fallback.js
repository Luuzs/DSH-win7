// Injected at build time into the two pinned LibreOffice Kit entry points.
let cfhPreferWasm = process.env.CFH_PDF_ENGINE === "wasm";
function cfhWasm() {
    const directory = dirname(fileURLToPath(import.meta.url)).replace(/([/\\])app\.asar([/\\])/, "$1app.asar.unpacked$2");
    return readEngine(resolve(directory, "../../libreoffice-kit-wasm/package.json"), "wasm", "wasm");
}
async function cfhWasmAfter(nativeError) {
    try { return await cfhWasm(); }
    catch (second) { throw new Error("Office 引擎加载失败：" + nativeError.message + "；备用引擎：" + second.message); }
}
async function cfhExecutePdf(execute, request, signal, engine) {
    if (request.format !== "pdf" || engine.backend !== "native") return execute(request, signal, engine);
    if (cfhPreferWasm) return execute(request, signal, await cfhWasm());
    try {
        return await execute(request, signal, engine);
    } catch (first) {
        signal.throwIfAborted();
        // Win7 loader crashes may reach Node as a broken pipe, a non-JSON
        // process exit, or a converter failure. Keep input/output policy errors.
        const code = first?.code;
        if (code && !["failed","timeout","invalid-output","unavailable","EPIPE","ECONNRESET","ENOENT"].includes(code)) throw first;
        try {
            const result = await execute(request, signal, await cfhWasm());
            cfhPreferWasm = true;
            return result;
        } catch (second) {
            signal.throwIfAborted();
            throw new ConversionError(second?.code || "failed", "本地 Office 转换失败。原生引擎：" + first.message + "；备用引擎：" + second.message);
        }
    }
}
