const cfhLauncher = process.env.CFH_STARTUP_LAUNCHER;
const cfhReadyFile = process.env.CFH_STARTUP_READY;

function cfhRecordStartupFailure(source, error) {
	if (!cfhReadyFile) return;
	try {
		const detail = error instanceof Error ? error.stack ?? error.message : String(error);
		appendFileSync(cfhReadyFile + ".diagnostic", `${new Date().toISOString()} ${source} ${detail.slice(0, 4096)}\n`);
	} catch {}
}

function cfhMarkQuitRequested() {
	if (!cfhReadyFile) return;
	try {
		writeFileSync(cfhReadyFile + ".quit", String(process.pid), "ascii");
	} catch {}
}

function cfhSetRelaunch(window) {
	if (process.platform !== "win32" || !cfhLauncher) return;
	try {
		window.setAppDetails({
			appId: "Intranet.CFH.Portable",
			appIconPath: process.execPath,
			relaunchCommand: `"${cfhLauncher}"`,
			relaunchDisplayName: "CFH"
		});
	} catch (error) {
		console.error("CFH taskbar relaunch setup failed", error);
	}
}

function cfhWindowReady(window) {
	if (!cfhReadyFile || window.isDestroyed() || !window.isVisible()) return;
	try {
		const temp = cfhReadyFile + "." + process.pid;
		writeFileSync(temp, String(process.pid), "ascii");
		renameSync(temp, cfhReadyFile);
	} catch (error) {
		console.error("CFH startup acknowledgement failed", error);
	}
}
