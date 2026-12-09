// Called once for each assembled message paired with its original step boundary.
function cfhRecordDecode(state, ms, reported, content) {
    if (!(ms > 0)) return;
    if (reported > 0) {
        state.decodeTokens += reported;
        state.decodeMs += ms;
        return;
    }
    let tokens = 0;
    for (const block of content || []) {
        const text = block.type === "tool-call" ? block.arguments :
            (block.type === "text" || block.type === "reasoning") ? block.text : "";
        if (typeof text !== "string") continue;
        for (const c of text) tokens += c.codePointAt(0) <= 127 ? 0.25 : 1;
    }
    if (tokens > 0) {
        state.estimatedTokens += tokens;
        state.estimatedMs += ms;
    }
}
